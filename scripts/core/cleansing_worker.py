import os
import json
import logging
import re
import sys
from uuid import UUID
from datetime import date, datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple, Generator
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup
import html
from dotenv import load_dotenv

try:
    import regex as safe_regex
except ImportError:
    safe_regex = None

# Add the parent directory to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from shared.utils import (
    clean_course_name,
    slugify,
    detect_course_modality,
    setup_lima_logging,
    normalize_url,
    TimeGuard,
    parse_start_date,
)
from shared.db_client import get_db_client, DatabaseClient
from shared.site_profile_policy import GLOBAL_EXCLUSIONS
from scripts.core.fg2_bounded_run import (
    FG2CohortManifest,
    InvalidControlledRun,
    cleanse_course_url,
    course_identity_url,
    cleansed_url_sha256_for_record,
    require_manifest_sha256,
    reviewed_exact_progress_missing,
    profile_url_policy_rejection,
    profile_gate_enabled,
    url_sha256,
    uuid_in_filter,
)

# Setup logging
load_dotenv()
logger = setup_lima_logging("CleansingWorker")
CANARY_RUN_METADATA_KEYS = (
    ("F10_PRODUCTION_CANARY_RUN_ID", "f10_production_canary_run_id"),
    ("F99_CERTIFICATION_CANARY_RUN_ID", "f99_certification_canary_run_id"),
)


def _active_canary_marker():
    for variable_name, metadata_key in CANARY_RUN_METADATA_KEYS:
        run_id = os.getenv(variable_name, "").strip()
        if run_id:
            return metadata_key, run_id
    return None, None


def _mark_canary_metadata(metadata):
    payload = dict(metadata or {})
    metadata_key, run_id = _active_canary_marker()
    if metadata_key and run_id:
        payload[metadata_key] = run_id
    return payload


def _metadata_dict(metadata):
    if isinstance(metadata, dict):
        return metadata
    if isinstance(metadata, str):
        try:
            parsed = json.loads(metadata)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _verify_canary_cleansed_row(db, item):
    metadata_key, run_id = _active_canary_marker()
    if not metadata_key or not run_id:
        return
    rows = db.select_pipeline_raise(
        'cleansed_programs',
        filters=f"url=eq.{quote(str(item['url']), safe='')}",
        columns='id,metadata',
        limit=2,
    )
    if len(rows) != 1 or _metadata_dict(rows[0].get('metadata')).get(metadata_key) != run_id:
        raise RuntimeError("canary provenance marker missing from cleansed_programs")


def _modality_evidence(raw_row, cleansed_url, modality):
    """Bind detected modality to the exact staging identity and content hash."""
    staging_id = str(raw_row.get("id") or "")
    institution_id = str(raw_row.get("institution_id") or "")
    raw_url = raw_row.get("url")
    content_sha = str(raw_row.get("content_hash") or "").lower()
    if (
        not staging_id
        or not institution_id
        or not isinstance(raw_url, str)
        or not raw_url.strip()
        or not isinstance(cleansed_url, str)
        or not cleansed_url.strip()
        or not re.fullmatch(r"[0-9a-f]{64}", content_sha)
    ):
        return None
    return {
        "version": 1,
        "source": "cleansing_text",
        "value": modality,
        "staging_id": staging_id,
        "institution_id": institution_id,
        "source_url_sha256": url_sha256(raw_url),
        "cleansed_url_sha256": url_sha256(cleansed_url),
        "source_content_sha256": content_sha,
    }

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')


def aggressive_html_clean(raw_html: str) -> str:
    if not raw_html: return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["head", "header", "footer", "nav", "aside", "script", "style", "noscript", "iframe", "svg"]):
        tag.decompose()

    noise_patterns = re.compile(r'header|footer|nav|menu|topbar|sidebar|social|copyright|breadcrumb|banner', re.I)
    for element in soup.find_all(True, {"class": noise_patterns}): element.decompose()
    for element in soup.find_all(True, {"id": noise_patterns}): element.decompose()

    text = soup.get_text(separator="\n", strip=True)
    text = html.unescape(text)
    text = re.sub(r'\n\s*\n+', '\n\n', text)
    text = re.sub(r'[ \t]+', ' ', text)
    return text.strip()

def course_temporal_context(raw_html: str, *, url: str = "", name: str = "") -> Tuple[str, str]:
    """Extract the current document's course outline, only for temporal evidence.

    Full educational text is cleaned separately and is never pruned here for
    Enrichment. Independent offers are identified by heading/URL and semantic
    article/section structure, not by a site-specific class or date ordering.
    Ambiguous primary identities yield no body date, never a related fallback.
    """
    soup = BeautifulSoup(raw_html or "", "html.parser")
    for tag in soup(["head", "header", "footer", "nav", "aside", "script", "style", "noscript"]):
        tag.decompose()

    def title_key(value):
        return slugify(value or "")

    def title_agrees(left, right):
        stop = {"curso", "programa", "maestria", "de", "en", "el", "la", "y", "del"}
        a, b = set(title_key(left).split("-")) - stop, set(title_key(right).split("-")) - stop
        return bool(a and b and (a <= b or b <= a))

    def identifies_other_course(linked):
        if linked is None or linked.has_attr("download"):
            return False
        target = urljoin(url, linked.get("href", ""))
        parsed = urlsplit(target)
        if parsed.scheme not in {"http", "https"} or normalize_url(target) == normalize_url(url):
            return False
        if re.search(r"\.(?:pdf|docx?|xlsx?|pptx?|zip|png|jpe?g|gif|svg|ics)$", parsed.path, re.I):
            return False
        label = linked.get_text(" ", strip=True)
        if title_key(label) in {current_key, primary_key}:
            return False  # another URL of this course is not another offer
        # A URL difference alone is not an offer: enrollment, contact and
        # brochure actions coexist with the current course's date fields.
        course_title = re.match(r"^(?:curso|programa|maestr[ií]a|diplomado|course|master|certificate)\b", label, re.I)
        label_tokens = set(title_key(label).split("-"))
        action_tokens = {"download", "form", "contact", "information", "enroll", "register", "admissions", "apply", "submit",
                         "descargar", "folleto", "brochure", "inscripcion", "contacto", "postular", "informacion", "formulario", "solicitar"}
        slug_tokens = set(title_key(parsed.path.rstrip("/").split("/")[-1]).split("-")) - action_tokens
        return bool(course_title or (len(slug_tokens) >= 2 and slug_tokens <= label_tokens))

    current_key = title_key(name)
    headings = soup.find_all("h1")
    exact = [h for h in headings if current_key and title_key(h.get_text(" ", strip=True)) == current_key]
    if len(exact) == 1:
        primary = exact[0]
    elif len(headings) == 1:
        if name and not title_agrees(name, headings[0].get_text(" ", strip=True)):
            return "", "ambiguous_course_identity"
        primary = headings[0]
    elif headings:
        return "", "ambiguous_course_identity"
    else:
        matches = [h for h in soup.find_all(re.compile(r"^h[1-6]$"))
                   if current_key and title_key(h.get_text(" ", strip=True)) == current_key]
        if len(matches) > 1:
            return "", "ambiguous_course_identity"
        primary = matches[0] if matches else None

    root = soup.body or soup
    # The current course can span hero/details/cohort sibling sections outside
    # main. Retain that document outline; prune independent offers below.
    primary_key = title_key(primary.get_text(" ", strip=True)) if primary else current_key
    # Related offers may precede or follow the current article. Never use DOM
    # position to choose their date. Keep multiple sections/cohorts of this one.
    section_label = re.compile(r"^(?:fecha|inicio|clases|horario|cohorte|edici[oó]n|admisi[oó]n|convocatoria|semestre|ciclo)\b", re.I)
    field_heading = re.compile(r"^(?:modalidad|duraci[oó]n|precio|requisitos|inversi[oó]n|ubicaci[oó]n)\s*:", re.I)
    owner_main = primary.find_parent("main") if primary else None
    inherited_articles = []
    if owner_main is not None:
        for article in owner_main.find_all("article"):
            h = article.find(re.compile(r"^h[1-6]$"))
            if h and field_heading.match(h.get_text(" ", strip=True)) and article.find_parent(["main", "section", "article"]) is owner_main:
                inherited_articles.append(article)
    for block in list(root.find_all(["article", "section"])):
        if block.parent is None or (primary and (block is primary or primary in block.descendants)):
            continue
        heading = block.find(re.compile(r"^h[1-6]$"))
        if not heading:
            continue
        label = heading.get_text(" ", strip=True)
        key = title_key(label)
        linked = heading.find("a", href=True) or heading.find_parent("a", href=True)
        foreign_link = identifies_other_course(linked)
        inherits_owner = len(inherited_articles) == 1 and block is inherited_articles[0]
        if not foreign_link and (key in {current_key, primary_key} or section_label.match(label) or inherits_owner):
            continue
        independent = block.name == "article" or heading.name == "h1" or foreign_link
        # A section with a distinct sub-article is an outline of other offers;
        # pruning the articles below suffices even without a related CSS class.
        if independent:
            block.decompose()

    # Non-semantic cards can still identify an independent offer by a heading
    # linked to a different course. Exclude only its own bounded container.
    for heading in list(root.find_all(re.compile(r"^h[1-6]$"))):
        if heading.parent is None or heading is primary:
            continue
        linked = heading.find("a", href=True) or heading.find_parent("a", href=True)
        foreign_link = identifies_other_course(linked)
        block = heading.find_parent(["article", "section", "li", "div"])
        label = heading.get_text(" ", strip=True)
        own_label = title_key(label) in {current_key, primary_key} or section_label.match(label) or field_heading.match(label)
        # A leaf outline with its own title and temporal value is an independent
        # offer even without an anchor or semantic article tag. Unknown titles
        # cannot donate their dates to the primary course.
        separate_outline = bool(
            not own_label and block is not None and block is not root
            and block.find(re.compile(r"^h[1-6]$")) is heading
            and _COURSE_TEMPORAL_VALUE.search(aggressive_html_clean(str(block)))
        )
        if heading.name != "h1" and not foreign_link and not separate_outline:
            continue
        if block is None or block is root or (primary and primary in block.descendants):
            return "", "ambiguous_course_identity"
        block.decompose()

    # Cards also use a title anchor without h1-h6. Its document URL identifies
    # another offer; resource/download links do not identify course documents.
    for linked in list(root.find_all("a", href=True)):
        if linked.parent is None or not identifies_other_course(linked):
            continue
        block = linked.find_parent(["article", "section", "li", "div"])
        if block is None or block is root or (primary and primary in block.descendants):
            continue
        if block.find(re.compile(r"^h[1-6]$")) or not linked.get_text(" ", strip=True):
            continue
        if _COURSE_TEMPORAL_VALUE.search(aggressive_html_clean(str(block))):
            block.decompose()

    if not primary and root.find(re.compile(r"^h[1-6]$")):
        return "", "ambiguous_course_identity"
    scope = "current_course_outline" if primary else "single_document_unheaded"
    if len(inherited_articles) > 1:
        scope = "ambiguous_course_blocks_excluded"
    return aggressive_html_clean(str(root)), scope


def detect_locations(text: str) -> List[str]:
    cities = ["Lima", "Arequipa", "Trujillo", "Chiclayo", "Piura", "Iquitos", "Cusco", "Chimbote", "Huancayo", "Tacna", "Ica", "Juliaca", "Ayacucho", "Cajamarca", "Pucallpa", "Sullana", "Huanuco", "Huánuco", "Chincha", "Tarapoto", "Puno", "Tumbes", "Talara", "Huaraz", "Cerro de Pasco", "Abancay", "Moquegua", "Ilo", "Puerto Maldonado"]
    found = []
    campus_matches = re.findall(r'(?:campus|sede|filial|local|ubicaci[óo]n)\s+([A-Z][a-zñáéíóú]+(?:\s+[A-Z][a-zñáéíóú]+)*)', text, re.IGNORECASE)
    if campus_matches:
        for match in campus_matches:
            c = match.strip()
            if c and c not in found: found.append(c)
    for city in cities:
        if re.search(r'\b' + city + r'\b', text, re.IGNORECASE):
            if city not in found: found.append(city)
    return found if found else ["Nacional/No especificado"]

def is_soft_404(text: str) -> bool:
    patterns = [r"p[áa]gina no encontrada", r"error 404", r"no existe la p[áa]gina", r"lo sentimos.*?p[áa]gina.*?no existe", r"404 - ", r"page not found"]
    return any(re.search(p, text.lower()) for p in patterns)

_COURSE_MONTH = (
    r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre|"
    r"january|february|march|april|may|june|july|august|september|october|november|december)"
)
_COURSE_DATE = (
    rf"(?:\d{{4}}[-/]\d{{1,2}}[-/]\d{{1,2}}|\d{{1,2}}[/-]\d{{1,2}}[/-]\d{{4}}|"
    rf"\d{{1,2}}\s+(?:de\s+)?{_COURSE_MONTH}(?:\s*,?\s+(?:de\s+)?\d{{4}})?|"
    rf"{_COURSE_MONTH}\s+(?:de\s+)?\d{{4}}|20\d{{2}})"
)
_COURSE_START_LABEL = (
    r"(?:fecha\s+de\s+inicio|inicio(?:\s+de\s+(?:clases|curso|programa|inscripciones))?|"
    r"inicia|comienza|start\s+date|clases(?:\s+(?:inician|comienzan))?)"
)
_COURSE_DATE_LABEL = (
    rf"(?:{_COURSE_START_LABEL}|admisi[oó]n|edici[oó]n|cohorte|convocatoria|semestre|ciclo|vencimiento)"
)
_COURSE_TEMPORAL_VALUE = re.compile(
    rf"\b{_COURSE_DATE_LABEL}\b[\s:–—-]*(?:el\s+|del\s+)?(?P<date>{_COURSE_DATE})(?!\w)",
    re.IGNORECASE,
)
_COURSE_START_VALUE = re.compile(
    rf"\b{_COURSE_START_LABEL}\b[\s:–—-]*(?:el\s+|del\s+)?(?P<date>{_COURSE_DATE})(?!\w)",
    re.IGNORECASE,
)


def _course_temporal_evidence(text: str, *, today: date, starts_only: bool = False):
    """Only a temporal label directly followed by a date binds a course offer.

    Whitespace permits HTML label/value siblings, but no wildcard can cross a
    requirement, biography, version or another section to find a remote year.
    """
    evidence = []
    pattern = _COURSE_START_VALUE if starts_only else _COURSE_TEMPORAL_VALUE
    for match in pattern.finditer(text or ""):
        value = match.group("date").strip()
        if re.fullmatch(r"20\d{2}", value):
            parsed = date(int(value), 1, 1)
            expired = int(value) < today.year
        else:
            parsed, expired = parse_start_date(value, today=today)
        if parsed is not None:
            evidence.append((parsed, expired, value))
    return evidence


def detect_obsolete_dates(text: str, url: str = "", name: str = "", *, today: date = None) -> Optional[str]:
    """Evaluate temporal evidence already scoped to the current course."""
    today = today or datetime.now().date()
    # URLs carry evidence only through explicit offer labels/date syntax; a
    # naked year in a product/version slug is not an expired edition.
    url_text = re.sub(r"(?<!\d)[-_/]|[-_/](?!\d)", " ", url or "")
    evidence = []
    for context in (name, url_text, text):
        evidence.extend(_course_temporal_evidence(context, today=today))
    if not evidence or any(not expired for _, expired, _ in evidence):
        return None
    latest, _, _ = max(evidence, key=lambda item: item[0])
    return f"obsolete_year_context:{latest.year}"

def extract_price(text: str) -> Tuple[Optional[float], str]:
    price_match = re.search(r'S/\.?\s*([\d,.]+)', text, re.IGNORECASE)
    if price_match:
        try:
            p = float(price_match.group(1).replace(",", ""))
            if 10 < p < 1000000: return p, "publicado"
        except Exception:
            pass
    return None, "consultar"


def detect_expired_start_date(text: str, *, today: date = None):
    """Fase 117: Busca menciones de fecha de inicio. Retorna (date_text, error_or_none).
    - (date_text, None): fecha encontrada y NO expirada → guardar en metadata
    - (None, error_msg): fecha expirada → descartar
    - (None, None): no se encontró fecha
    """
    evidence = _course_temporal_evidence(text, today=today or datetime.now().date(), starts_only=True)
    if not evidence:
        return None, None
    # Current/future offerings take precedence over a historical edition
    # elsewhere on the same page; do not discard based on the oldest year.
    current = [item for item in evidence if not item[1]]
    _, expired, value = max(current or evidence, key=lambda item: item[0])
    return (None, f"expired_start_date:{value}") if expired else (value, None)

class CleansingWorker:
    def __init__(self, db_client: Optional[DatabaseClient] = None) -> None:
        self.db = db_client or get_db_client()
        self._cohort_manifest_entries: Dict[str, Dict[str, Any]] = {}
        self.profiles = self._load_profiles()
        self.profile_exclusions_by_inst: Dict[str, List[Any]] = {}
        self._profiles_by_inst: Dict[str, Dict[str, Any]] = {}
        self.invalid_profile_exclusions: set[str] = set()
        self.exclusions = self._load_exclusions()
        # Fase 100: pipeline_enabled supersedes pipeline_ready, with temporary fallback.
        self.ready_inst_ids = {
            str(p['institution_id']) for p in self.profiles
            if (
                isinstance(p, dict)
                and self._gate_enabled(p, 'pipeline_enabled')
                and self._institution_profile_key(p.get('institution_id'))
                not in self.invalid_profile_exclusions
            )
        }
        # Fase 79C: Noise patterns cargados desde DB con fallback hardcodeado
        self.default_noise_name_patterns = [
            r'agradecimiento',
            r'thank.?\s*you',
            r'gracias',
            r'matr[ií]culas?\s+abiert',
            r'inscr[ií]bete',
            r'^facultad\s+de\b',
            r'^universidad.+?\|',
        ]
        # NOTA: noise_name_patterns NO se carga globalmente. Se obtiene por institución
        # vía _get_noise_patterns_for_inst() para evitar que patrones de una institución
        # afecten a otras. Ver Fase 79C reapertura.

        # Páginas que son solo contenedores y no cursos reales
        # Fase 72: hub_patterns diferencian landing page vs subpáginas vía /?$ (regex)
        # /idiomas/?$ bloquea /idiomas pero NO /idiomas/english-media
        self.hub_patterns = [
            r'ulima\.edu\.pe/?$',
            r'up\.edu\.pe/?$',
            r'/programas-de-especializacion/?$',
            r'/pregrado/?$',
            r'/posgrado/?$',
            r'/maestrias/?$',
            r'/idiomas/?$',
            r'/educacion-ejecutiva/?$',
            r'/educacion-ejecutiva/cursos-talleres/?$',
            r'/educacion-ejecutiva/certificacion/?$',
        ]

    def is_hub_page(self, url: str) -> bool:
        return any(re.search(p, url.lower()) for p in self.hub_patterns)

    @staticmethod
    def _institution_profile_key(institution_id: Any) -> Optional[str]:
        if not isinstance(institution_id, (str, UUID)):
            return None
        try:
            return str(UUID(str(institution_id)))
        except (ValueError, TypeError, AttributeError):
            return None

    @staticmethod
    def _raw_profile_exclusions(profile: Dict[str, Any]) -> Optional[List[str]]:
        patterns = profile.get('exclusion_patterns', [])
        if patterns is None:
            return []
        if isinstance(patterns, str):
            try:
                patterns = json.loads(patterns)
            except (json.JSONDecodeError, TypeError):
                return None
        if not isinstance(patterns, list) or any(
            not isinstance(pattern, str) or not pattern.strip()
            for pattern in patterns
        ):
            return None
        return list(dict.fromkeys(patterns))

    @staticmethod
    def _exclusion_key(pattern: str) -> str:
        return pattern if pattern.startswith('re:') else pattern.casefold()

    def _compile_exclusions(self, patterns: List[str], *, strict: bool = False) -> List[Any]:
        compiled: List[Any] = []
        for exc in dict.fromkeys(patterns):
            if exc.startswith('re:'):
                pat = exc[3:]
                if not self._is_safe_profile_regex(pat):
                    logger.warning("FG2_CLEANSING_PROFILE_EXCLUSION category=unsafe_regex_skipped")
                    if strict:
                        raise ValueError("invalid_profile_exclusion_policy")
                    continue
                try:
                    re.compile(pat)
                except re.error:
                    logger.warning("FG2_CLEANSING_PROFILE_EXCLUSION category=invalid_regex_skipped")
                    if strict:
                        raise ValueError("invalid_profile_exclusion_policy")
                    continue
                compiled.append(('re', pat))
            else:
                compiled.append(exc.casefold())
        return compiled

    def _load_exclusions(self) -> List[Any]:
        profiles_by_inst: Dict[str, Dict[str, Any]] = {}
        raw_by_inst: Dict[str, List[str]] = {}
        invalid_profile_exclusions: set[str] = set()
        for profile in self.profiles or []:
            if not isinstance(profile, dict):
                continue
            institution_key = self._institution_profile_key(profile.get('institution_id'))
            if institution_key is None:
                logger.warning("FG2_CLEANSING_PROFILE category=invalid_institution_id")
                continue
            if institution_key in profiles_by_inst:
                raise RuntimeError("duplicate_institution_site_profile")
            profiles_by_inst[institution_key] = profile
            raw_patterns = self._raw_profile_exclusions(profile)
            if raw_patterns is None:
                logger.warning("FG2_CLEANSING_PROFILE_EXCLUSION category=invalid_policy_shape")
                invalid_profile_exclusions.add(institution_key)
                raw_patterns = []
            raw_by_inst[institution_key] = raw_patterns

        self._profiles_by_inst = profiles_by_inst
        global_keys = {self._exclusion_key(pattern) for pattern in GLOBAL_EXCLUSIONS}
        self.profile_exclusions_by_inst = {}
        for institution_key, patterns in raw_by_inst.items():
            scoped_patterns = [
                pattern for pattern in patterns
                if self._exclusion_key(pattern) not in global_keys
            ]
            try:
                self.profile_exclusions_by_inst[institution_key] = self._compile_exclusions(
                    scoped_patterns, strict=True
                )
            except ValueError:
                logger.warning("FG2_CLEANSING_PROFILE_EXCLUSION category=invalid_policy_pattern")
                invalid_profile_exclusions.add(institution_key)
                # Keep valid rules active for direct classification. The owner
                # is still fail-closed before any row can be promoted.
                self.profile_exclusions_by_inst[institution_key] = self._compile_exclusions(
                    [pattern for pattern in scoped_patterns if not pattern.startswith('re:')]
                )
        self.invalid_profile_exclusions = invalid_profile_exclusions
        # These rules are global by contract and are also the exact defaults
        # written by seed_site_profiles; profile-specific additions stay scoped.
        return self._compile_exclusions(list(GLOBAL_EXCLUSIONS))

    def _load_profiles(self) -> List[Dict[str, Any]]:
        try:
            return self.db.select_pipeline_raise('institution_site_profiles') or []
        except Exception as e:
            logger.error(f"Error loading site profiles: {e}")
            raise

    @staticmethod
    def _gate_enabled(profile: Dict[str, Any], gate_name: str) -> bool:
        return profile_gate_enabled(profile, gate_name)

    @staticmethod
    def _is_safe_profile_regex(pattern: str) -> bool:
        if not isinstance(pattern, str) or len(pattern) > 200:
            return False
        unsafe = [r'(\([^)]*[*+][^)]*\))+[*+]', r'\\[1-9]', r'\(\?([=!<])']
        return not any(re.search(expr, pattern) for expr in unsafe)

    @staticmethod
    def _safe_profile_search(pattern: str, text: str, max_len: int = 2000):
        text = str(text or '')[:max_len]
        if safe_regex:
            try:
                return safe_regex.search(pattern, text, safe_regex.IGNORECASE, timeout=0.05)
            except TimeoutError:
                logger.warning(f"Profile regex timed out and was rejected: {pattern}")
                return None
            except Exception as e:
                logger.warning(f"Profile regex rejected: {pattern} ({e})")
                return None
        return re.search(pattern, text, re.IGNORECASE)

    # Fase 62C: Perfil-driven cleansing helpers
    def _get_profile_for_inst(self, inst_id) -> Dict[str, Any]:
        key = self._institution_profile_key(inst_id)
        return getattr(self, '_profiles_by_inst', {}).get(key, {}) if key else {}

    def _get_institution_website(self, inst_id) -> str:
        if not inst_id:
            return ""
        if not hasattr(self, '_inst_websites'):
            self._inst_websites = {}
        if inst_id not in self._inst_websites:
            inst = self.db.select_service_raise(
                'institutions',
                filters=f'id=eq.{inst_id}',
                columns='website_url',
            )
            if inst and len(inst) > 0:
                self._inst_websites[inst_id] = inst[0].get('website_url', '') or ''
            else:
                self._inst_websites[inst_id] = ''
        return self._inst_websites.get(inst_id, '')

    def _apply_title_cleansing(self, raw_name: str, profile: Dict[str, Any]) -> str:
        if not raw_name:
            return raw_name
        name = raw_name.strip()
        # Remove prefixes
        for prefix in profile.get('title_prefix_removals') or []:
            if name.lower().startswith(prefix.lower()):
                name = name[len(prefix):].strip()
        # Split on separators and take first meaningful part
        for sep in profile.get('title_split_separators') or []:
            if sep in name:
                parts = [p.strip() for p in name.split(sep) if p.strip()]
                if parts:
                    name = parts[0]
        return name

    def _extract_h1_name(self, html_content: str) -> str:
        if not html_content:
            return ""
        import re
        m = re.search(r'<h1[^>]*>(.*?)</h1>', html_content, re.DOTALL | re.IGNORECASE)
        if not m:
            return ""
        h1_text = re.sub(r'<[^>]+>', ' ', m.group(1))
        h1_text = re.sub(r'\s+', ' ', h1_text).strip()
        return h1_text

    def _get_noise_patterns_for_inst(self, inst_id) -> List[str]:
        """
        Retorna noise patterns de la institución específica.
        Si la institución no tiene patrones, usa fallback hardcodeado.
        Esto evita que patrones de una institución afecten a otras.
        Genérico: funciona para cualquier institución.
        """
        profile = self._get_profile_for_inst(inst_id) if inst_id else {}
        patterns = profile.get('noise_patterns', []) if isinstance(profile, dict) else []
        if isinstance(patterns, list) and len(patterns) > 0:
            validated = []
            for pat in patterns:
                if not isinstance(pat, str):
                    continue
                if not self._is_safe_profile_regex(pat):
                    logger.warning(f"ReDoS-risk noise pattern rejected: {pat}")
                    continue
                try:
                    re.compile(pat, re.IGNORECASE)
                except re.error as e:
                    logger.warning(f"Invalid noise regex '{pat}': {e}")
                    continue
                validated.append(pat)
            if validated:
                return sorted(validated)
        return list(self.default_noise_name_patterns)

    def _extract_price_with_regex(self, text: str, profile: Dict[str, Any]):
        profile_regex = profile.get('price_regex')
        if profile_regex:
            if not self._is_safe_profile_regex(profile_regex):
                logger.warning("Unsafe price_regex rejected")
                return extract_price(text)
            match = self._safe_profile_search(profile_regex, text, max_len=10000)
            if match:
                try:
                    price_str = match.group(1) if match.lastindex else match.group(0)
                    price_str = price_str.replace(',', '').replace('S/', '').replace('s/', '').strip()
                    price = float(price_str)
                    if 10 < price < 1000000:
                        return price, "publicado"
                except (ValueError, IndexError):
                    pass
        return extract_price(text)

    def _get_base_url(self, url: str) -> str:
        return cleanse_course_url(url)

    def _url_exclusion_reason(self, url: str, institution_id: str) -> Optional[str]:
        low_url = str(url or "").lower()
        institution_key = self._institution_profile_key(institution_id)
        scoped_exclusions = getattr(self, 'profile_exclusions_by_inst', {}).get(institution_key, [])
        for exc in [*self.exclusions, *scoped_exclusions]:
            if isinstance(exc, tuple) and exc[0] == 're':
                if self._safe_profile_search(exc[1], low_url):
                    return f"hard_db_exclusion:regex:{exc[1]}"
            elif isinstance(exc, re.Pattern):
                if exc.search(low_url[:2000]):
                    return f"hard_db_exclusion:regex:{exc.pattern}"
            elif isinstance(exc, str) and exc in low_url:
                return f"hard_db_exclusion:{exc}"
        return None

    def _profile_url_exclusion_reason(self, identity_url: str, institution_id: str) -> Optional[str]:
        """Apply URL exclusions before cleansing collapses a detail path to its parent."""
        profile = self._get_profile_for_inst(institution_id)
        raw_patterns = self._raw_profile_exclusions(profile)
        if raw_patterns is None:
            return None  # The caller marks this owner as an error before grouping.
        policy_profile = dict(profile)
        policy_profile['exclusion_patterns'] = list(dict.fromkeys([*GLOBAL_EXCLUSIONS, *raw_patterns]))
        website = self._get_institution_website(institution_id)
        rejection = profile_url_policy_rejection(
            identity_url,
            website or identity_url,
            policy_profile,
            role="course_detail",
        )
        if rejection != "excluded_by_profile":
            return self._url_exclusion_reason(identity_url, institution_id)
        # Preserve the existing cleansing reason while using the shared URL
        # policy's terminal-slash equivalence before the grouping suffix is lost.
        reason = self._url_exclusion_reason(identity_url, institution_id)
        if reason:
            return reason
        if identity_url and not identity_url.endswith('/'):
            return self._url_exclusion_reason(f"{identity_url}/", institution_id)
        return "hard_db_exclusion:profile_exclusion"

    def _persisted_refresh_cleansed_key(self, raw: Dict[str, Any], candidate_url: str):
        """Keep the existing DB key for a manifest-bound refresh, never infer it by URL alone."""
        staging_id = str(raw.get("id") or "").lower()
        entry = self._cohort_manifest_entries.get(staging_id)
        if not isinstance(entry, dict) or entry.get("kind") != "refresh_existing":
            return candidate_url, None

        owner_id = str(raw.get("institution_id") or "").lower()
        course_id = str(entry.get("course_id") or "").lower()
        if (
            not staging_id
            or not owner_id
            or entry.get("staging_id", "").lower() != staging_id
            or entry.get("institution_id", "").lower() != owner_id
            or not course_id
            or url_sha256(raw.get("url", "")) != entry.get("url_sha256")
        ):
            raise RuntimeError("cleansed refresh manifest identity is invalid")

        expected_cleansed_sha = entry.get("cleansed_url_sha256")
        if not expected_cleansed_sha:
            expected_cleansed_sha = url_sha256(candidate_url)
        if url_sha256(candidate_url) != expected_cleansed_sha:
            raise RuntimeError("cleansed refresh manifest key is invalid")

        existing_rows = self.db.select_pipeline_raise(
            "cleansed_programs",
            filters=f"staging_id=eq.{quote(staging_id, safe='')}",
            columns="id,staging_id,institution_id,url,status",
            limit=2,
        )
        if not existing_rows:
            # A refresh can have no prior cleansing row; in that case the ordinary
            # canonical key is the only key supported by the current lineage.
            return candidate_url, None
        if len(existing_rows) != 1:
            raise RuntimeError("cleansed refresh lineage is ambiguous")

        existing = existing_rows[0]
        persisted_url = existing.get("url")
        persisted_url_sha = url_sha256(persisted_url) if isinstance(persisted_url, str) else None
        persisted_key_is_semantic = persisted_url_sha == expected_cleansed_sha
        persisted_raw_key_matches_semantic_lineage = (
            persisted_url_sha == entry.get("url_sha256")
            and cleansed_url_sha256_for_record(
                str(raw.get("url") or ""),
                effective_url=raw.get("effective_url"),
                canonical_url=raw.get("canonical_url"),
            ) == expected_cleansed_sha
        )
        if (
            str(existing.get("staging_id") or "").lower() != staging_id
            or str(existing.get("institution_id") or "").lower() != owner_id
            or not isinstance(persisted_url, str)
            or not persisted_url.strip()
            or not (persisted_key_is_semantic or persisted_raw_key_matches_semantic_lineage)
            or existing.get("status") not in {"pending", "processing", "enriched"}
        ):
            raise RuntimeError("cleansed refresh persisted key is not bound to the manifest")

        cleansed_id = str(existing.get("id") or "").lower()
        enriched_rows = self.db.select_pipeline_raise(
            "enriched_programs",
            filters=f"cleansed_id=eq.{quote(cleansed_id, safe='')}",
            columns="id,cleansed_id,institution_id,url,status",
            limit=2,
        )
        course_rows = self.db.select_service_raise(
            "courses",
            filters=f"id=eq.{quote(course_id, safe='')}",
            columns="id,institution_id,url",
            limit=2,
        )
        if (
            not cleansed_id
            or len(enriched_rows) != 1
            or len(course_rows) != 1
            or str(enriched_rows[0].get("cleansed_id") or "").lower() != cleansed_id
            or str(enriched_rows[0].get("institution_id") or "").lower() != owner_id
            or enriched_rows[0].get("status") not in {"pending", "synced"}
            or url_sha256(enriched_rows[0].get("url", "")) != url_sha256(persisted_url)
            or str(course_rows[0].get("id") or "").lower() != course_id
            or str(course_rows[0].get("institution_id") or "").lower() != owner_id
            or course_identity_url(str(course_rows[0].get("url") or ""))
            != course_identity_url(persisted_url)
            or course_identity_url(str(enriched_rows[0].get("url") or ""))
            != course_identity_url(persisted_url)
        ):
            raise RuntimeError("cleansed refresh downstream lineage does not match the manifest")
        return persisted_url, cleansed_id

    def stream_pending_staging(
        self,
        batch_size: int = 100,
        max_iterations: int = 10000,
        institution_id: Optional[str] = None,
        max_records: Optional[int] = None,
        cohort_manifest: Optional[FG2CohortManifest] = None,
    ) -> Generator[Dict[str, Any], None, None]:
        """Streams pending staging records using lock RPC if available, falls back to simple select."""
        if cohort_manifest is not None:
            entries = cohort_manifest.payload["entries"]
            if not entries:
                return
            staging_ids = cohort_manifest.staging_ids
            filters = uuid_in_filter("id", staging_ids)
            records = self.db.select_all_pipeline(
                "staging_raw",
                filters=filters,
                order="id.asc",
            )
            cohort_manifest.assert_stage_records(
                records,
                allowed_ids=staging_ids,
                stage="cleansing",
                require_exact=True,
            )
            entry_by_id = {entry["staging_id"].lower(): entry for entry in entries}
            self._cohort_manifest_entries = entry_by_id
            institution_by_id = {
                entry["staging_id"].lower(): entry["institution_id"].lower()
                for entry in entries
            }
            for row in records:
                row_id = row["id"].lower()
                entry = entry_by_id[row_id]
                if row.get("status") != "pending":
                    raise InvalidControlledRun("cleansing cohort row is not pending")
                if str(row.get("institution_id", "")).lower() != institution_by_id[row_id]:
                    raise InvalidControlledRun("cleansing cohort institution changed")
                if str(row.get("institution_id")) not in self.ready_inst_ids:
                    raise InvalidControlledRun("cleansing cohort institution is no longer enabled")
                if url_sha256(row.get("url", "")) != entry["url_sha256"]:
                    raise InvalidControlledRun("cleansing cohort URL hash changed")
                if row.get("content_hash") != entry["content_sha256"]:
                    raise InvalidControlledRun("cleansing cohort content hash changed")
                if institution_id and str(row.get("institution_id")) != str(institution_id):
                    raise InvalidControlledRun("cleansing cohort conflicts with institution filter")
                yield row
            return
        seen_ids: set = set()
        iterations = 0
        rpc_failures = 0
        rpc_fallback = False
        yielded = 0
        while True:
            if max_records is not None and yielded >= max_records:
                break
            iterations += 1
            if iterations > max_iterations:
                logger.warning(f"Max iterations ({max_iterations}) reached. Breaking loop.")
                break
            active_batch_size = batch_size
            if max_records is not None:
                active_batch_size = min(batch_size, max(max_records - yielded, 0))
                if active_batch_size <= 0:
                    break
            try:
                # Try atomic lock via RPC first (PG17-safe, UPDATE+RETURNING atomico)
                if not rpc_fallback:
                    locked = self.db.rpc('lock_staging_records', {"inst_id": institution_id, "batch_size": active_batch_size})
                    if locked and len(locked) > 0:
                        rpc_failures = 0
                        current_ids = {r['id'] for r in locked if isinstance(r, dict)}
                        if current_ids.issubset(seen_ids):
                            logger.warning("Detected repeated IDs from lock_staging_records. Breaking to prevent infinite loop.")
                            break
                        seen_ids.update(current_ids)
                        for record in locked:
                            if isinstance(record, dict):
                                if max_records is not None and yielded >= max_records:
                                    break
                                record_id = record.get('id')
                                if not record_id:
                                    raise RuntimeError("lock_staging_records returned row without id")
                                verified = self.db.select_pipeline_raise(
                                    'staging_raw',
                                    filters=f"id=eq.{quote(str(record_id), safe='')}",
                                    columns='id,institution_id,status',
                                    limit=1,
                                )
                                if (
                                    len(verified) != 1
                                    or verified[0].get('status') != 'processing'
                                    or (
                                        institution_id
                                        and str(verified[0].get('institution_id')) != str(institution_id)
                                    )
                                ):
                                    raise RuntimeError("lock_staging_records returned non-cohort or unlocked row")
                                yielded += 1
                                yield record
                        continue
                    if locked is not None:
                        break
                    rpc_failures += 1
                    if rpc_failures >= 3:
                        logger.warning(f"RPC lock_staging_records failed {rpc_failures} consecutive times. Switching to fallback-only mode.")
                        rpc_fallback = True
                # Fallback: simple select (no lock)
                filters = "status=eq.pending"
                if institution_id:
                    filters = f"{filters}&institution_id=eq.{quote(str(institution_id), safe='')}"
                batch = self.db.select_pipeline_raise('staging_raw', filters=filters, limit=active_batch_size)
                if not batch: break
                for record in batch:
                    if max_records is not None and yielded >= max_records:
                        break
                    yielded += 1
                    yield record
            except Exception as e:
                logger.error(f"Error streaming pending staging: {e}")
                raise

    def is_invalid_course(self, name: str, description: str, url: str, clean_text: str = "", institution_id: str = "") -> Optional[str]:
        if name is None: name = ""
        if description is None: description = ""
        if url is None: url = ""

        low_url, low_name = url.lower(), name.lower()
        # Check if URL is the institution's homepage (noise)
        if institution_id:
            website = self._get_institution_website(str(institution_id))
            if website:
                normalized_website = website.rstrip('/').lower()
                normalized_url = url.rstrip('/').lower()
                if normalized_url == normalized_website:
                    return "is_institution_homepage"
        exclusion_reason = self._url_exclusion_reason(url, institution_id)
        if exclusion_reason:
            return exclusion_reason

        # Fase 79C: Noise name patterns por institución (no global)
        noise_patterns = self._get_noise_patterns_for_inst(institution_id)
        for pat in noise_patterns:
            try:
                if self._safe_profile_search(pat, low_name):
                    return f"noise_name_pattern:{pat}"
            except re.error:
                continue
        if is_soft_404(f"{name} {clean_text}"): return "soft_404_detected"
        if not name or len(name) < 3: return "name_too_short"
        return None

    def process_batch(self, batch: List[Dict[str, Any]]) -> int:
        groups: Dict[str, List[Dict[str, Any]]] = {}
        cleansed_batch, staging_updates, processed_count = [], [], 0
        for raw in batch:
            institution_key = self._institution_profile_key(raw.get('institution_id'))
            if institution_key is None:
                raise RuntimeError("invalid_institution_identity")
            if institution_key not in self._profiles_by_inst:
                raise RuntimeError("missing_institution_site_profile")
            if institution_key in self.invalid_profile_exclusions:
                staging_updates.append({
                    "id": raw['id'],
                    "status": "error",
                    "metadata": _mark_canary_metadata({
                        "processing_error": "invalid_profile_exclusion_policy"
                    }),
                })
                continue
            identity = normalize_url(raw.get('canonical_url') or raw.get('effective_url') or raw['url'])
            exclusion_reason = self._profile_url_exclusion_reason(identity, institution_key)
            if exclusion_reason:
                staging_updates.append({
                    "id": raw['id'],
                    "status": "discarded",
                    "metadata": _mark_canary_metadata({"discard_reason": exclusion_reason}),
                })
                continue
            base = self._get_base_url(identity)
            if base not in groups: groups[base] = []
            groups[base].append(raw)

        expected_cleansed_ids_by_url = {}
        for base_url, members in groups.items():
            member_institutions = {
                self._institution_profile_key(m.get('institution_id')) for m in members
            }
            if len(member_institutions) != 1:
                raise RuntimeError("cross_institution_url_collision")
            combined_html, combined_desc = "", ""
            best_raw_name = None

            # Find the best name among siblings
            for m in members:
                m_url = m['url'].lower()
                m_name = m.get('raw_name')
                if m_name and len(m_name) > 5:
                    # Preference for presentation pages or shorter names that don't look like URLs
                    if '/presentacion' in m_url:
                        best_raw_name = m_name
                        break
                    if not best_raw_name or len(m_name) < len(best_raw_name):
                        best_raw_name = m_name

            for m in members:
                combined_html += f"\n--- URL: {m['url']} ---\n" + (m.get('raw_html') or "")
                combined_desc += f" {m.get('raw_description') or ''}"

            main_raw = members[0]
            for m in members:
                if normalize_url(m['url']) == normalize_url(base_url):
                    main_raw = m
                    break

            # Use the best name found if main_raw has none
            final_raw_name = best_raw_name or main_raw.get('raw_name', '')
            # H1 fallback: if raw_name is too generic (short or just institution name), extract from <h1>
            if final_raw_name and len(final_raw_name.strip()) <= 20:
                h1_name = self._extract_h1_name(main_raw.get('raw_html', ''))
                if h1_name and len(h1_name) > len(final_raw_name):
                    final_raw_name = h1_name

            inst_id, clean_text_context = main_raw['institution_id'], aggressive_html_clean(combined_html)

            # Filtros de Calidad y Hubs
            discard_reason = self.is_invalid_course(final_raw_name, combined_desc, base_url, clean_text_context, institution_id=inst_id)
            if not discard_reason and self.is_hub_page(base_url): discard_reason = "is_hub_page"
            temporal_contexts = [course_temporal_context(
                m.get('raw_html') or '', url=m.get('canonical_url') or m.get('effective_url') or m['url'],
                name=m.get('raw_name') or final_raw_name,
            ) for m in members]
            temporal_text = '\n'.join(text for text, _ in temporal_contexts)
            temporal_scope = sorted({status for _, status in temporal_contexts})
            if not discard_reason: discard_reason = detect_obsolete_dates(temporal_text, base_url, final_raw_name)
            regex_start_date = None
            if not discard_reason:
                regex_start_date, discard_reason_dates = detect_expired_start_date(temporal_text)
                discard_reason = discard_reason_dates

            if discard_reason:
                for m in members: staging_updates.append({"id": m['id'], "status": "discarded", "metadata": _mark_canary_metadata({"discard_reason": discard_reason})})
                continue

            clean_name = clean_course_name(final_raw_name)
            # Fase 62C: Perfil-driven title cleansing (prefix removal, separator splitting)
            profile = self._get_profile_for_inst(inst_id)
            clean_name = self._apply_title_cleansing(clean_name, profile)
            combined_full_text = f"{clean_name}\n{combined_desc}\n{clean_text_context}"
            mode, locations = detect_course_modality(combined_full_text), detect_locations(combined_full_text)
            # Fase 62C: Perfil-driven price extraction with profile regex
            price, p_status = self._extract_price_with_regex(combined_full_text, profile)

            cleansed_key_url, expected_cleansed_id = self._persisted_refresh_cleansed_key(
                main_raw, base_url
            )
            if expected_cleansed_id:
                if cleansed_key_url in expected_cleansed_ids_by_url:
                    raise RuntimeError("cleansed refresh key is reused by multiple cohort rows")
                expected_cleansed_ids_by_url[cleansed_key_url] = expected_cleansed_id

            cleansed_batch.append({
                "staging_id": main_raw['id'], "institution_id": inst_id, "url": cleansed_key_url,
                "effective_url": main_raw.get('effective_url'), "canonical_url": main_raw.get('canonical_url'),
                "clean_name": clean_name, "clean_description": combined_full_text[:15000],
                "modality": mode, "location": ", ".join(locations), "base_price": price, "currency": "PEN", "status": "pending",
                "metadata": _mark_canary_metadata({"raw_name": final_raw_name, "price_status": p_status, "cleansed_at": datetime.now().isoformat(), "locations_list": locations, "sibling_urls": [m['url'] for m in members],
                                                   "regex_price": price, "regex_start_date": regex_start_date, "temporal_scope": temporal_scope,
                                                   "modality_evidence": _modality_evidence(main_raw, cleansed_key_url, mode)})
            })
            for m in members: staging_updates.append({"id": m['id'], "status": "processed"})
            processed_count += len(members)

        if cleansed_batch:
            # Try atomic RPC promotion first. RPC errors must not trigger the
            # non-atomic fallback because the server-side outcome is unknown.
            for item in cleansed_batch:
                url_value = item.get('url')
                if not isinstance(url_value, str) or url_value.strip().lower() in {'', 'none', 'null'}:
                    raise RuntimeError("invalid_cleansed_url")
                existing_rows = self.db.select_pipeline_raise(
                    'cleansed_programs',
                    filters=f"url=eq.{quote(url_value.strip(), safe='')}",
                    columns='id,staging_id,institution_id',
                    limit=2,
                )
                if len(existing_rows) > 1:
                    raise RuntimeError("cleansed URL key is ambiguous before promotion")
                existing = existing_rows[0] if existing_rows else {}
                expected_id = expected_cleansed_ids_by_url.get(url_value)
                if expected_id and (
                    not existing
                    or str(existing.get("id") or "").lower() != expected_id
                    or str(existing.get("staging_id") or "").lower()
                    != str(item.get("staging_id") or "").lower()
                ):
                    raise RuntimeError("cleansed refresh key changed before atomic promotion")
                if existing and str(existing.get('institution_id')) != str(item['institution_id']):
                    raise RuntimeError("cross_institution_url_collision")
            staging_ids = [u['id'] for u in staging_updates if u['status'] == 'processed']
            rpc_result = self.db.rpc_raise('atomic_cleansing_promote', {
                "p_staging_ids": staging_ids,
                "p_cleansed_data": cleansed_batch
            })
            if rpc_result:
                # The RPC promotes processed rows atomically. Discarded rows
                # are outside its input and still need a proven status write.
                for update in staging_updates:
                    if update['status'] != 'processed':
                        self.db.patch_raise(
                            'staging_raw',
                            filters=f"id=eq.{update['id']}",
                            data={"status": update['status'], "metadata": update.get('metadata', {})},
                        )
                logger.info(f"Promoted {len(cleansed_batch)} courses via RPC (Consolidated {processed_count} URLs).")
            else:
                # A falsey normal RPC result permits the idempotent fallback.
                upsert_result = self.db.upsert('cleansed_programs', cleansed_batch, on_conflict="url")
                if not upsert_result:
                    raise RuntimeError("Fallback upsert failed for cleansed_programs")
                for update in staging_updates:
                    self.db.patch_raise(
                        'staging_raw',
                        filters=f"id=eq.{update['id']}",
                        data={"status": update['status'], "metadata": update.get('metadata', {})},
                    )
                logger.info(f"Promoted {len(cleansed_batch)} courses (Consolidated {processed_count} URLs).")
            for item in cleansed_batch:
                _verify_canary_cleansed_row(self.db, item)
        else:
            # No cleansed batch, just update staging_raw statuses
            for update in staging_updates:
                self.db.patch_raise(
                    'staging_raw',
                    filters=f"id=eq.{update['id']}",
                    data={"status": update['status'], "metadata": update.get('metadata', {})},
                )
        return processed_count

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run cleansing worker")
    parser.add_argument("--institution-id", help="Optional exact institution UUID for a cohort-limited run")
    parser.add_argument("--limit", type=int, default=None, help="Maximum staging records to consume")
    parser.add_argument("--cohort-manifest", help="Exact controlled-run manifest; disables global queue selection")
    parser.add_argument("--cohort-manifest-sha256", help="Expected manifest digest from the harvesting job")
    args = parser.parse_args()

    try:
        args.cohort_manifest_sha256 = require_manifest_sha256(
            args.cohort_manifest, args.cohort_manifest_sha256
        )
    except InvalidControlledRun as exc:
        parser.error(str(exc))

    worker = CleansingWorker()
    guard = TimeGuard(max_seconds=3500, logger=logger)
    logger.info("--- Starting Station 1.5: High Fidelity Smart Sync ---")
    total_processed, batch_accumulator = 0, []
    total_seen = 0
    batch_size = min(200, args.limit) if args.limit is not None else 200
    cohort_manifest = None
    if args.cohort_manifest:
        cohort_manifest = FG2CohortManifest.load(
            args.cohort_manifest,
            expected_sha256=args.cohort_manifest_sha256,
            expected_run_id=os.getenv("GITHUB_RUN_ID", ""),
            expected_run_attempt=int(os.getenv("GITHUB_RUN_ATTEMPT", "")),
            expected_source_sha=os.getenv("GITHUB_SHA", ""),
            expected_approved_lot_selection=os.getenv("FG2_APPROVED_LOT_SELECTION", "").strip() or None,
            allow_empty=True,
        )
    for record in worker.stream_pending_staging(
        batch_size=batch_size,
        institution_id=args.institution_id,
        max_records=args.limit,
        cohort_manifest=cohort_manifest,
    ):
        if guard.should_exit:
            logger.warning(f"⚠️ [TIME_GUARD] Shutdown durante cleansing. Procesados: {total_processed}")
            break
        if args.limit is not None and total_seen >= args.limit:
            logger.info(f"Cleansing canary limit reached: {args.limit} staging records")
            break
        total_seen += 1
        # Fase 100: saltar registros de instituciones sin pipeline habilitado
        inst_id = record.get('institution_id')
        if inst_id and str(inst_id) not in worker.ready_inst_ids:
            worker.db.patch_raise('staging_raw', filters=f"id=eq.{record['id']}", data={'status': 'skipped', 'processing_error': 'pipeline_gate=false'})
            continue
        batch_accumulator.append(record)
        if len(batch_accumulator) >= 100:
            total_processed += worker.process_batch(batch_accumulator)
            batch_accumulator = []
            guard.tick(every=10)
    if batch_accumulator and not guard.should_exit:
        total_processed += worker.process_batch(batch_accumulator)
    logger.info(f"Session finished. Total staging URLs processed: {total_processed} | Time: {guard.elapsed_hours:.2f}h")
    if reviewed_exact_progress_missing(cohort_manifest, total_processed):
        logger.error("FG2_REVIEWED_EXACT_PROGRESS stage=cleansing result=FAIL category=zero_cleansed_promotions")
        sys.exit(1)
