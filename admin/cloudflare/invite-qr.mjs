// Fixed QR Model 2, version 5-L, byte mode, mask 0. One block of 108+26
// codewords. Only the locally constructed otpauth URI is encoded.
export function qrRows(secret) {
  if (typeof secret !== 'string' || !/^[A-Z2-7]{16,48}$/.test(secret)) throw new Error();
  const uri = 'otpauth://totp/StudiaMatch:Alta?secret=' + secret + '&issuer=StudiaMatch';
  if (uri.length > 106) throw new Error();
  const bits = (value, n) => value.toString(2).padStart(n, '0');
  const data = '0100' + bits(uri.length, 8) + [...uri].map(c => bits(c.charCodeAt(0), 8)).join('') + '0000';
  const words = data.match(/.{8}/g).map(s => parseInt(s, 2));
  for (let pad = 0; words.length < 108; pad++) words.push(pad % 2 ? 17 : 236);

  // Reed-Solomon parity in GF(256), primitive polynomial 0x11d.
  function mul(a, b) {
    let product = 0;
    for (; b; b >>= 1) {
      if (b & 1) product ^= a;
      a = (a << 1) ^ (a & 128 ? 0x11d : 0);
    }
    return product;
  }
  let gen = [1];
  for (let i = 0, power = 1; i < 26; i++, power = mul(power, 2)) {
    gen = [...gen, 0].map((v, j) => j ? v ^ mul(gen[j - 1], power) : v);
  }
  const work = words.concat(Array(26).fill(0));
  for (let i = 0; i < 108; i++) {
    const lead = work[i];
    gen.forEach((v, j) => { work[i + j] ^= mul(v, lead); });
  }
  const payload = words.concat(work.slice(108)).map(n => bits(n, 8)).join('') + '0000000';
  const size = 37;
  const rows = Array.from({ length: size }, () => Array(size).fill(null));
  for (let i = 0; i < size; i++) rows[6][i] = rows[i][6] = 1 - i % 2;
  for (const [x, y] of [[3, 3], [33, 3], [3, 33], [30, 30]]) {
    const r = x === 30 ? 2 : 4;
    for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) {
      if (rows[y + dy]?.[x + dx] === undefined) continue;
      const d = Math.max(Math.abs(dx), Math.abs(dy));
      rows[y + dy][x + dx] = Number(r === 2 ? d !== 1 : d !== 2 && d !== 4);
    }
  }
  for (let i = 0; i < 15; i++) {
    const bit = (0x77c4 >> i) & 1;
    if (i < 8) rows[i < 6 ? i : i + 1][8] = rows[8][36 - i] = bit;
    else rows[8][i === 8 ? 7 : 14 - i] = rows[22 + i][8] = bit;
  }
  rows[29][8] = 1;
  let index = 0, up = true;
  for (let right = 36; right > 0; right -= 2, up = !up) {
    if (right === 6) right--;
    for (let i = 0; i < size; i++) for (const x of [right, right - 1]) {
      const y = up ? 36 - i : i;
      if (rows[y][x] === null) rows[y][x] = Number(payload[index++]) ^ Number((x + y) % 2 === 0);
    }
  }
  if (index !== payload.length) throw new Error();
  return rows.map(row => row.join(''));
}
