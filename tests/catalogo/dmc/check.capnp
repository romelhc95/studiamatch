using W = import "/workerd/workerd.capnp";
const config :W.Config = (services=[(name="internet",network=(allow=[])),(name="dmc",
 worker=(modules=[(name="control.mjs",esModule=embed "control.mjs")],
 compatibilityDate="2026-10-19",compatibilityFlags=["nodejs_compat","fetch_redirect_error"]))]);
