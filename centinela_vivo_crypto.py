#!/usr/bin/env python3
"""
BOTCDA Fase 2 - Centinela Vivo en Nube (Cripto Spot + DeFi Orca) v2.1
- Cero dependencias externas (100% Python stdlib -> arranque en ~3s para ahorrar minutos en repo privado)
- Cadena multi-fuente sin bloqueo geografico (GitHub Actions EE.UU.):
  1) Binance Vision (data-api.binance.vision - oficial Binance Spot, sin bloqueo EE.UU.)
  2) Binance US (api.binance.us)
  3) KuCoin Public API
  4) Kraken Public API
  5) Binance Global (api.binance.com)
  Con consultas livianas solo de simbolos activos + enfriamiento inteligente por proveedor (cero rate-limit)
- Evalua precios cada 3 segundos y envia 1 mensaje nuevo silencioso por cada bloque (~50 min)
  que ademas se actualiza en vivo cada 1 minuto (editMessageText -> visible en chat, sin sonido)
- Alertas push inmediatas (<= 3s) en Stop Loss, Proximidad SL (<= 2%), T1 (Breakeven +15%),
  Trailing Stop, Targets Infinitos (T2 +35%, T3 +50%, T4 +75%, T5 +100%...) y DeFi Centinela 85% / Fuera de Rango
- Se detiene al instante cuando BOTCDA cambia el switch a SEGUIMIENTO LOCAL (activo: false)
- Auto-relevo limpio cada 50 minutos mientras existan posiciones activas
"""

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HANDOFF_FILE = "botcda_cloud_handoff.json"
WORKFLOW_FILE = "centinela_vivo.yml"
MAX_BLOCK_SECONDS = 50 * 60     # 50 minutos por bloque para relevo seguro
REMOTE_CHECK_INTERVAL = 15      # Verificar cada 15s si BOTCDA retomo seguimiento local
PEAK_SYNC_INTERVAL = 10 * 60    # Persistir nuevo maximo en GitHub cada 10 min si subio >= 0.3%
PROVIDER_COOLDOWN_SEC = 10 * 60 # Enfriar proveedor bloqueado/caido durante 10 min para no insistir
PRICE_OUTAGE_ALERT_SEC = 120    # Alertar si ninguna fuente devuelve precios durante 2 min

DIRECTORIO_BASE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TELEGRAM_BOT_TOKEN = ""
DEFAULT_TELEGRAM_CHAT_ID = ""

_PROVIDER_COOLDOWN_UNTIL = {}
_PROVIDER_FAIL_STREAK = {}
_LAST_ACTIVE_PROVIDER = None


def ahora_peru_str():
    tz_peru = timezone(timedelta(hours=-5))
    return datetime.now(tz_peru).strftime("%d/%m/%Y %H:%M:%S")


def ahora_utc_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fmt_precio(p):
    if p is None or p <= 0:
        return "$0.00"
    if p < 0.0001:
        return f"${p:.8f}"
    if p < 0.01:
        return f"${p:.6f}"
    if p < 1.0:
        return f"${p:.4f}"
    return f"${p:,.2f}"


def get_telegram_creds():
    tok = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    cid = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    if tok and cid:
        return tok, cid

    for ruta in (
        os.path.join(DIRECTORIO_BASE, "telegram_credenciales.txt"),
        "telegram_credenciales.txt",
        os.path.join("Negocios Crypto", "telegram_credenciales.txt"),
    ):
        if os.path.exists(ruta):
            try:
                with open(ruta, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not tok and line.startswith("TELEGRAM_BOT_TOKEN="):
                            tok = line.split("=", 1)[1].strip()
                        elif not cid and line.startswith("TELEGRAM_CHAT_ID="):
                            cid = line.split("=", 1)[1].strip()
                if tok and cid:
                    return tok, cid
            except Exception:
                pass

    return tok or DEFAULT_TELEGRAM_BOT_TOKEN, cid or DEFAULT_TELEGRAM_CHAT_ID


def tg_call(method, payload):
    tok, _ = get_telegram_creds()
    if not tok:
        return None
    url = f"https://api.telegram.org/bot{tok}/{method}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8"))
        except Exception:
            body = {"ok": False, "description": str(e)}
        if "parse_mode" in payload and "parse" in str(body.get("description", "")).lower():
            p2 = dict(payload)
            p2.pop("parse_mode", None)
            try:
                req2 = urllib.request.Request(url, data=json.dumps(p2).encode("utf-8"), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req2, timeout=10) as r2:
                    return json.loads(r2.read().decode("utf-8"))
            except Exception:
                return body
        return body
    except Exception as e:
        print(f"[TG WARN] {method}: {e}")
        return None


def tg_send(text, silent=False):
    _, cid = get_telegram_creds()
    res = tg_call("sendMessage", {
        "chat_id": cid,
        "text": text.strip(),
        "parse_mode": "Markdown",
        "disable_notification": bool(silent),
        "disable_web_page_preview": True
    })
    if res and res.get("ok"):
        return res.get("result", {}).get("message_id")
    return None


def tg_edit_or_send(message_id, text, silent=True):
    _, cid = get_telegram_creds()
    if message_id:
        res = tg_call("editMessageText", {
            "chat_id": cid,
            "message_id": int(message_id),
            "text": text.strip(),
            "parse_mode": "Markdown",
            "disable_web_page_preview": True
        })
        if res and res.get("ok"):
            return int(message_id)
        desc = str((res or {}).get("description", "")).lower()
        if "message is not modified" in desc:
            return int(message_id)
    return tg_send(text, silent=silent)


def gh_token():
    return (os.environ.get("GH_PAT_RELAY") or os.environ.get("GITHUB_TOKEN") or "").strip()


def gh_request(method, path, body_dict=None):
    tok = gh_token()
    repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if not tok or not repo:
        return 0, None
    url = f"https://api.github.com/repos/{repo}/{path.lstrip('/')}"
    headers = {
        "Authorization": f"Bearer {tok}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "BOTCDA-Centinela-Crypto/2.1",
        "X-GitHub-Api-Version": "2022-11-28"
    }
    data = None
    if body_dict is not None:
        data = json.dumps(body_dict).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode("utf-8")
            return e.code, (json.loads(raw) if raw else {})
        except Exception:
            return e.code, None
    except Exception as e:
        print(f"[GH WARN] {method} {path}: {e}")
        return 0, None


def fetch_remote_handoff():
    code, data = gh_request("GET", f"contents/{HANDOFF_FILE}")
    if code == 200 and isinstance(data, dict) and data.get("content"):
        raw = base64.b64decode(data["content"].replace("\n", "")).decode("utf-8")
        return json.loads(raw), data.get("sha")
    return None, None


def save_remote_handoff(handoff, sha, message):
    b64 = base64.b64encode(json.dumps(handoff, indent=2, ensure_ascii=False).encode("utf-8")).decode("ascii")
    branch = (os.environ.get("GITHUB_REF_NAME") or "main").strip()
    payload = {
        "message": message,
        "content": b64,
        "branch": branch
    }
    if sha:
        payload["sha"] = sha
    code, resp = gh_request("PUT", f"contents/{HANDOFF_FILE}", payload)
    if code in (200, 201):
        new_sha = (resp or {}).get("content", {}).get("sha") or sha
        return True, new_sha
    if code == 409:
        remote, fresh_sha = fetch_remote_handoff()
        if remote and not remote.get("activo", True):
            return False, fresh_sha
        if fresh_sha:
            payload["sha"] = fresh_sha
            code2, resp2 = gh_request("PUT", f"contents/{HANDOFF_FILE}", payload)
            if code2 in (200, 201):
                return True, (resp2 or {}).get("content", {}).get("sha") or fresh_sha
    return False, sha


def dispatch_next_relay():
    code, _ = gh_request("POST", "dispatches", {"event_type": "centinela-auto-relevo"})
    if code in (200, 201, 204):
        return True
    branch = (os.environ.get("GITHUB_REF_NAME") or "main").strip()
    code2, _ = gh_request("POST", f"actions/workflows/{WORKFLOW_FILE}/dispatches", {"ref": branch})
    return code2 in (200, 201, 204)


def extract_required_usdt_symbols(positions):
    """Obtiene la lista minima exacta de pares *USDT requeridos para ahorrar peso API y evitar rate-limits."""
    alias = {"WSOL": "SOL", "WBTC": "BTC", "WETH": "ETH", "CBBTC": "BTC", "JLP": "SOL"}
    stables = {"USDC", "USDT", "USD", "PYUSD", "DAI"}
    needed = set()
    for pos in positions:
        if pos.get("stop_loss_triggered"):
            continue
        sym = str(pos.get("symbol", "")).upper().strip()
        tipo = str(pos.get("tipo_activo", "")).upper()
        if not sym:
            continue
        if "/" in sym or "-" in sym or tipo == "DEFI":
            sep = "/" if "/" in sym else "-"
            parts = [x.strip() for x in sym.split(sep)] if sep in sym else [sym]
            base = alias.get(parts[0], parts[0])
            quote = alias.get(parts[1], parts[1]) if len(parts) > 1 else "USDC"
            if base and base not in stables:
                needed.add(f"{base}USDT")
            if quote and quote not in stables:
                needed.add(f"{quote}USDT")
        else:
            if sym.endswith("USDT") or sym.endswith("USDC") or sym.endswith("BTC"):
                needed.add(sym)
            else:
                needed.add(f"{sym}USDT")
    return sorted(needed)


def _http_get_json(url, timeout=6):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "BOTCDA-Centinela/2.1",
            "Accept": "application/json"
        }
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _is_provider_on_cooldown(name):
    return time.time() < _PROVIDER_COOLDOWN_UNTIL.get(name, 0)


def _mark_provider_ok(name):
    global _LAST_ACTIVE_PROVIDER
    _PROVIDER_FAIL_STREAK[name] = 0
    _PROVIDER_COOLDOWN_UNTIL.pop(name, None)
    if _LAST_ACTIVE_PROVIDER != name:
        print(f"[PRECIO] Fuente activa: {name}")
        _LAST_ACTIVE_PROVIDER = name


def _mark_provider_fail(name, reason, hard_block=False):
    streak = _PROVIDER_FAIL_STREAK.get(name, 0) + 1
    _PROVIDER_FAIL_STREAK[name] = streak
    if hard_block or streak >= 2:
        _PROVIDER_COOLDOWN_UNTIL[name] = time.time() + PROVIDER_COOLDOWN_SEC
        print(f"[PRECIO WARN] {name} en enfriamiento {PROVIDER_COOLDOWN_SEC // 60}m ({reason})")
    else:
        print(f"[PRECIO WARN] {name} fallo temporal ({reason})")


def _fetch_binance_like(provider_name, base_url, required_symbols):
    """Consulta liviana por batch (?symbols=[...]) con respaldo por simbolo individual o lista completa."""
    result = {}
    if required_symbols:
        qs = urllib.parse.quote(json.dumps(required_symbols, separators=(",", ":")))
        try:
            items = _http_get_json(f"{base_url}?symbols={qs}", timeout=6)
            if isinstance(items, list):
                for it in items:
                    if "symbol" in it and "price" in it:
                        result[it["symbol"].upper()] = float(it["price"])
            if result:
                return result
        except urllib.error.HTTPError as e:
            if e.code in (451, 403, 418, 429):
                raise
            # HTTP 400 ocurre si alguno de los simbolos no existe en ese exchange -> consultar uno por uno
            for s in required_symbols:
                try:
                    it = _http_get_json(f"{base_url}?symbol={urllib.parse.quote(s)}", timeout=5)
                    if isinstance(it, dict) and "symbol" in it and "price" in it:
                        result[it["symbol"].upper()] = float(it["price"])
                except urllib.error.HTTPError as e2:
                    if e2.code in (451, 403, 418, 429):
                        raise
                except Exception:
                    pass
            return result

    items = _http_get_json(base_url, timeout=7)
    if isinstance(items, list):
        for it in items:
            if "symbol" in it and "price" in it:
                result[it["symbol"].upper()] = float(it["price"])
    return result


def _fetch_kucoin(required_symbols):
    result = {}
    for sym in required_symbols:
        if sym.endswith("USDT"):
            k_sym = f"{sym[:-4]}-USDT"
        elif sym.endswith("USDC"):
            k_sym = f"{sym[:-4]}-USDC"
        else:
            continue
        try:
            d = _http_get_json(f"https://api.kucoin.com/api/v1/market/orderbook/level1?symbol={urllib.parse.quote(k_sym)}", timeout=6)
            price = ((d or {}).get("data") or {}).get("price")
            if price and float(price) > 0:
                result[sym] = float(price)
        except urllib.error.HTTPError as e:
            if e.code in (451, 403, 429):
                raise
        except Exception:
            pass
    return result


def _fetch_kraken(required_symbols):
    result = {}
    for sym in required_symbols:
        try:
            d = _http_get_json(f"https://api.kraken.com/0/public/Ticker?pair={urllib.parse.quote(sym)}", timeout=6)
            res = (d or {}).get("result") or {}
            if res:
                first = next(iter(res.values()))
                c_arr = first.get("c") if isinstance(first, dict) else None
                if c_arr and float(c_arr[0]) > 0:
                    result[sym] = float(c_arr[0])
        except urllib.error.HTTPError as e:
            if e.code in (451, 403, 429):
                raise
        except Exception:
            pass
    return result


def fetch_market_prices(required_symbols):
    """
    Cadena resiliente de 5 proveedores con enfriamiento inteligente.
    Retorna: (price_map, provider_name)
    """
    providers = [
        ("Binance Vision", lambda: _fetch_binance_like("Binance Vision", "https://data-api.binance.vision/api/v3/ticker/price", required_symbols)),
        ("Binance US", lambda: _fetch_binance_like("Binance US", "https://api.binance.us/api/v3/ticker/price", required_symbols)),
        ("KuCoin", lambda: _fetch_kucoin(required_symbols)),
        ("Kraken", lambda: _fetch_kraken(required_symbols)),
        ("Binance Global", lambda: _fetch_binance_like("Binance Global", "https://api.binance.com/api/v3/ticker/price", required_symbols)),
    ]

    # Primera pasada: solo proveedores fuera de enfriamiento
    for pass_idx in (0, 1):
        for name, fn in providers:
            if pass_idx == 0 and _is_provider_on_cooldown(name):
                continue
            if pass_idx == 1 and not _is_provider_on_cooldown(name):
                continue
            try:
                pmap = fn()
                if pmap:
                    _mark_provider_ok(name)
                    return pmap, name
                _mark_provider_fail(name, "respuesta vacia", hard_block=False)
            except urllib.error.HTTPError as e:
                _mark_provider_fail(name, f"HTTP {e.code}", hard_block=(e.code in (451, 403, 418, 429)))
            except Exception as e:
                _mark_provider_fail(name, str(e), hard_block=False)

    return {}, None


def resolve_price(pos, price_map):
    sym = str(pos.get("symbol", "")).upper().strip()
    tipo = str(pos.get("tipo_activo", "")).upper()
    if not price_map:
        return None

    if sym in price_map:
        return price_map[sym]
    if f"{sym}USDT" in price_map:
        return price_map[f"{sym}USDT"]

    if "/" in sym or "-" in sym or tipo == "DEFI":
        sep = "/" if "/" in sym else "-"
        parts = [x.strip() for x in sym.split(sep)] if sep in sym else [sym]
        base = parts[0]
        quote = parts[1] if len(parts) > 1 else "USDC"
        alias = {"WSOL": "SOL", "WBTC": "BTC", "WETH": "ETH", "CBBTC": "BTC", "JLP": "SOL"}
        b_sym = alias.get(base, base)
        q_sym = alias.get(quote, quote)
        if q_sym in ("USDC", "USDT", "USD", "PYUSD", "DAI"):
            return price_map.get(f"{b_sym}USDT")
        p_base = price_map.get(f"{b_sym}USDT")
        p_quote = price_map.get(f"{q_sym}USDT")
        if p_base and p_quote and p_quote > 0:
            return p_base / p_quote
    return None


def next_target_label(entry, live, be):
    if entry <= 0:
        return "T1 (BE +15%)"
    t1 = be if be > 0 else (entry * 1.15)
    ladder = [
        ("T1 (BE +15%)", t1),
        ("T2 (+35%)", entry * 1.35),
        ("T3 (+50%)", entry * 1.50),
        ("T4 (+75%)", entry * 1.75),
        ("T5 (+100%)", entry * 2.00),
    ]
    for name, price in ladder:
        if live < price:
            return f"{name}: {fmt_precio(price)}"
    next_pct = ((int(((live / entry - 1.0) * 100.0) // 50) + 1) * 50)
    next_num = 5 + max(1, (next_pct - 100) // 50)
    return f"T{next_num} (+{next_pct}%): {fmt_precio(entry * (1.0 + next_pct / 100.0))}"


def build_live_board_text(positions, interval_sec, heartbeat_sec, source_name=None, stale_sec=0):
    if source_name and stale_sec < 30:
        fuente_str = f"{source_name} ✓"
    elif stale_sec >= 30:
        fuente_str = f"⚠️ Sin datos hace {int(stale_sec)}s"
    else:
        fuente_str = "Conectando..."

    lines = [
        "🛡️ *BOTCDA CENTINELA VIVO — CRIPTO & DEFI*",
        f"⏱️ *Pulso:* {ahora_peru_str()} (GMT-5) | Escaneo: {interval_sec}s",
        f"📡 *Fuente en vivo:* {fuente_str}",
        "━━━━━━━━━━━━━━━━━━━━━"
    ]
    for p in positions:
        sym = p.get("symbol", "?")
        mkt = p.get("market", "Cripto")
        tipo = str(p.get("tipo_activo", "CRIPTO")).upper()
        entry = float(p.get("entry_price", 0) or 0)
        sl = float(p.get("stop_loss_price", 0) or 0)
        live = float(p.get("current_price", entry) or entry)
        be = float(p.get("breakeven_price", 0) or 0)
        upper = float(p.get("upper_target_price", 0) or be)
        high = float(p.get("highest_price_seen", live) or live)

        pnl_pct = ((live - entry) / entry * 100.0) if entry > 0 else 0.0
        dist_sl = ((live - sl) / live * 100.0) if live > 0 and sl > 0 else 0.0

        icon = "🚨" if p.get("stop_loss_triggered") else ("🟢" if pnl_pct >= 0 else "🟡")
        if tipo == "DEFI" and upper > sl:
            rng_pct = max(0.0, min(100.0, ((live - sl) / (upper - sl)) * 100.0))
            lines.append(f"{icon} *{sym}* ({mkt})")
            lines.append(f"• Precio: *{fmt_precio(live)}* | Rango: *{rng_pct:.1f}%*")
            lines.append(f"• Inf/SL: {fmt_precio(sl)} | Sup: {fmt_precio(upper)}")
        else:
            trail_tag = " | Trailing ✓" if p.get("trailing_stop_active") else ""
            nxt = next_target_label(entry, live, be)
            lines.append(f"{icon} *{sym}* ({mkt})")
            lines.append(f"• Precio: *{fmt_precio(live)}* ({pnl_pct:+.2f}%) | Máx: {fmt_precio(high)}")
            lines.append(f"• SL: *{fmt_precio(sl)}* (Dist: {dist_sl:+.2f}%){trail_tag}")
            lines.append(f"• Próx. Objetivo: {nxt}")
    lines.append("━━━━━━━━━━━━━━━━━━━━━")
    lines.append("🔇 _Reporte silencioso (1 mensaje nuevo por bloque ~50m, actualizado cada 1m). Alertas SL/Targets llegan al instante._")
    return "\n".join(lines)


def evaluate_positions(positions):
    """Evalua SL, proximidad, T1 (Breakeven +15%), Trailing, Targets infinitos y DeFi 85%. Retorna True si hubo hito."""
    milestone = False
    fixed_targets = [(2, 35.0), (3, 50.0), (4, 75.0), (5, 100.0)]

    for p in positions:
        if p.get("stop_loss_triggered"):
            continue

        sym = p.get("symbol", "")
        mkt = p.get("market", "Cripto")
        tipo = str(p.get("tipo_activo", "CRIPTO")).upper()
        entry = float(p.get("entry_price", 0) or 0)
        sl = float(p.get("stop_loss_price", 0) or 0)
        live = float(p.get("current_price", 0) or 0)
        be = float(p.get("breakeven_price", 0) or (entry * 1.15))
        high = float(p.get("highest_price_seen", entry) or entry)
        targets_done = list(p.get("targets_notified") or [])

        if entry <= 0 or live <= 0:
            continue

        if live > high:
            p["highest_price_seen"] = live
            high = live

        pnl_pct = ((live - entry) / entry) * 100.0
        dist_sl_pct = ((live - sl) / live) * 100.0 if sl > 0 else 99.0

        # --- MODO DEFI (RANGO CLMM ORCA) ---
        if tipo == "DEFI":
            upper = float(p.get("upper_target_price", 0) or be)
            if sl > 0 and live <= sl:
                p["stop_loss_triggered"] = True
                p["status"] = "🚨 DEFI FUERA DE RANGO INFERIOR / SL"
                tg_send(
                    f"🚨 *ALERTA CRÍTICA DEFI — LÍMITE INFERIOR ALCANZADO*\n"
                    f"📅 {ahora_peru_str()} (GMT-5)\n"
                    f"• *Pool:* {sym} ({mkt})\n"
                    f"• *Precio Actual:* {fmt_precio(live)}\n"
                    f"• *Límite Inferior / SL:* {fmt_precio(sl)}\n"
                    f"• *Acción:* Rebalancear o retirar liquidez de inmediato en Orca."
                )
                milestone = True
                continue
            if upper > sl > 0:
                rng_pos = ((live - sl) / (upper - sl)) * 100.0
                if live >= upper and "DEFI_UPPER" not in targets_done:
                    targets_done.append("DEFI_UPPER")
                    p["targets_notified"] = targets_done
                    p["status"] = "🚀 DEFI SUPERÓ LÍMITE SUPERIOR"
                    tg_send(
                        f"🚀 *ALERTA DEFI — LÍMITE SUPERIOR ALCANZADO*\n"
                        f"📅 {ahora_peru_str()} (GMT-5)\n"
                        f"• *Pool:* {sym} ({mkt})\n"
                        f"• *Precio Actual:* {fmt_precio(live)} | *Límite Sup:* {fmt_precio(upper)}\n"
                        f"• Tu liquidez pasó a 100% estable/quote. Cosecha comisiones y evalúa reabrir rango."
                    )
                    milestone = True
                elif (rng_pos <= 15.0 or rng_pos >= 85.0) and not p.get("proximity_warn_notified"):
                    p["proximity_warn_notified"] = True
                    p["status"] = f"⚠️ CENTINELA DEFI ({rng_pos:.0f}%)"
                    borde = "INFERIOR (riesgo SL)" if rng_pos <= 15.0 else "SUPERIOR"
                    tg_send(
                        f"⚠️ *CENTINELA DEFI 85% ACTIVADO*\n"
                        f"📅 {ahora_peru_str()} (GMT-5)\n"
                        f"• *Pool:* {sym} ({mkt})\n"
                        f"• *Precio:* {fmt_precio(live)} | Posición en rango: *{rng_pos:.1f}%* (cerca del borde {borde})."
                    )
                    milestone = True
            continue

        # --- MODO CRIPTO SPOT ---
        # 1. Stop Loss alcanzado
        if sl > 0 and live <= sl:
            p["stop_loss_triggered"] = True
            p["status"] = "🚨 STOP LOSS ALCANZADO"
            tg_send(
                f"🚨 *BOTCDA ALERTA CRÍTICA — STOP LOSS ALCANZADO*\n"
                f"📅 {ahora_peru_str()} (GMT-5)\n"
                f"• *Activo:* {sym} ({mkt})\n"
                f"• *Precio Actual:* {fmt_precio(live)} ({pnl_pct:+.2f}%)\n"
                f"• *Stop Loss:* {fmt_precio(sl)}\n"
                f"• Verifica ejecución inmediata de protección en {mkt}."
            )
            milestone = True
            continue

        # 2. Proximidad peligrosa al SL (<= 2.0%)
        if sl > 0 and dist_sl_pct <= 2.0 and not p.get("proximity_warn_notified"):
            p["proximity_warn_notified"] = True
            p["status"] = "⚠️ CERCA DEL STOP LOSS"
            tg_send(
                f"⚠️ *ADVERTENCIA — CERCA DEL STOP LOSS*\n"
                f"📅 {ahora_peru_str()} (GMT-5)\n"
                f"• *Activo:* {sym} ({mkt})\n"
                f"• *Precio:* {fmt_precio(live)} (a solo *{dist_sl_pct:.2f}%* del SL {fmt_precio(sl)})\n"
                f"• *PnL:* {pnl_pct:+.2f}%"
            )
            milestone = True

        # 3. Target 1 (Breakeven +15%) -> Subir SL a precio de entrada y activar Trailing Stop
        if be > 0 and live >= be and not p.get("breakeven_notified"):
            p["breakeven_notified"] = True
            p["trailing_stop_active"] = True
            p["stop_loss_price"] = entry
            p["status"] = "✓ T1 (BREAKEVEN) + TRAILING ACTIVO"
            tg_send(
                f"✅ *BOTCDA TARGET 1 (BREAKEVEN +15%) ALCANZADO*\n"
                f"📅 {ahora_peru_str()} (GMT-5)\n"
                f"• *Activo:* {sym} ({mkt})\n"
                f"• *Precio:* {fmt_precio(live)} ({pnl_pct:+.2f}%)\n"
                f"• *Acción en {mkt}:* Sube tu Stop Loss a *{fmt_precio(entry)}* (precio de entrada) para blindar 100% tu capital."
            )
            milestone = True
        elif p.get("trailing_stop_active"):
            decs = 6 if entry < 0.01 else (4 if entry < 2.0 else 2)
            new_trail = round(high * 0.94, decs)
            if new_trail > float(p.get("stop_loss_price", 0)) * 1.02:
                p["stop_loss_price"] = new_trail
                tg_send(
                    f"📈 *TRAILING STOP SUBIDO (NUEVO PISO BLINDADO)*\n"
                    f"📅 {ahora_peru_str()} (GMT-5)\n"
                    f"• *Activo:* {sym} ({mkt})\n"
                    f"• *Precio:* {fmt_precio(live)} ({pnl_pct:+.2f}%) | *Máximo:* {fmt_precio(high)}\n"
                    f"• *Nuevo SL sugerido en {mkt}:* *{fmt_precio(new_trail)}*"
                )
                milestone = True

        # 4. Targets fijos T2..T5 (+35%, +50%, +75%, +100%)
        for t_num, t_pct in fixed_targets:
            t_key = f"T{t_num}_{int(t_pct)}"
            if pnl_pct >= t_pct and t_key not in targets_done:
                targets_done.append(t_key)
                p["targets_notified"] = targets_done
                decs = 6 if entry < 0.01 else (4 if entry < 2.0 else 2)
                sl_sug = max(float(p.get("stop_loss_price", 0)), round(live * 0.94, decs))
                tg_send(
                    f"🎯 *TARGET {t_num} ALCANZADO (+{t_pct:.0f}%)* 🚀\n"
                    f"📅 {ahora_peru_str()} (GMT-5)\n"
                    f"• *Activo:* {sym} ({mkt})\n"
                    f"• *Entrada:* {fmt_precio(entry)} | *Actual:* *{fmt_precio(live)}* ({pnl_pct:+.2f}%)\n"
                    f"• *SL blindado sugerido:* *{fmt_precio(sl_sug)}*"
                )
                milestone = True

        # 5. Targets Infinitos T6..TN (+150%, +200%, +250%... sin limite)
        if pnl_pct >= 150.0:
            n_extra = int((pnl_pct - 100.0) // 50.0)
            for idx in range(1, n_extra + 1):
                t_num = 5 + idx
                t_pct = 100.0 + (idx * 50.0)
                t_key = f"T{t_num}_{int(t_pct)}"
                if t_key not in targets_done:
                    targets_done.append(t_key)
                    p["targets_notified"] = targets_done
                    mult = 1.0 + (t_pct / 100.0)
                    tg_send(
                        f"👑 *MEGATENDENCIA INFINITA — TARGET {t_num} (+{t_pct:.0f}% / {mult:.1f}X)* 💎\n"
                        f"📅 {ahora_peru_str()} (GMT-5)\n"
                        f"• *Activo:* {sym} ({mkt})\n"
                        f"• *Entrada:* {fmt_precio(entry)} | *Actual:* *{fmt_precio(live)}* ({pnl_pct:+.2f}%)\n"
                        f"• *SL Trailing actual:* *{fmt_precio(p['stop_loss_price'])}*"
                    )
                    milestone = True

    return milestone


def main():
    handoff, sha = fetch_remote_handoff()
    if not handoff:
        if os.path.exists(HANDOFF_FILE):
            with open(HANDOFF_FILE, "r", encoding="utf-8") as f:
                handoff = json.load(f)
        else:
            print("[CENTINELA] No existe botcda_cloud_handoff.json. Finalizando.")
            return

    if not handoff.get("activo", False):
        print("[CENTINELA] activo=false. No hay seguimiento en nube solicitado. Saliendo.")
        return

    positions = handoff.get("posiciones") or []
    active_pos = [p for p in positions if not p.get("stop_loss_triggered")]
    if not active_pos:
        print("[CENTINELA] Sin posiciones abiertas. Desactivando relevo para ahorrar minutos.")
        handoff["activo"] = False
        handoff["desactivado_utc"] = ahora_utc_iso()
        save_remote_handoff(handoff, sha, "centinela: sin posiciones activas [skip ci]")
        return

    interval_sec = max(3, int(handoff.get("intervalo_segundos", 3) or 3))
    heartbeat_sec = max(30, int(handoff.get("pulso_vida_segundos", 60) or 60))
    required_symbols = extract_required_usdt_symbols(positions)

    print(f"[CENTINELA CRYPTO/DEFI v2.1] Vigilando {len(active_pos)} posicion(es) ({', '.join(required_symbols)}) cada {interval_sec}s (pulso {heartbeat_sec}s).")

    # Primera lectura de precios con cadena multi-fuente sin bloqueo geografico
    now_ts = time.time()
    last_price_ok_ts = 0.0
    last_source = None
    outage_alerted = False

    pmap, src = fetch_market_prices(required_symbols)
    if pmap:
        last_price_ok_ts = time.time()
        last_source = src
        for p in positions:
            pr = resolve_price(p, pmap)
            if pr and pr > 0:
                p["current_price"] = pr
                if pr > float(p.get("highest_price_seen", 0) or 0):
                    p["highest_price_seen"] = pr

    # Evaluar hitos inmediatamente por si ocurrio algo durante el relevo
    initial_milestone = evaluate_positions(positions)
    stale_s = 0 if last_price_ok_ts > 0 else 999

    # Enviar SIEMPRE 1 mensaje nuevo silencioso al iniciar cada bloque (~50m) para visibilidad constante sin sonido
    board_txt = build_live_board_text(positions, interval_sec, heartbeat_sec, source_name=last_source, stale_sec=stale_s)
    live_msg_id = tg_send(board_txt, silent=True)
    if live_msg_id:
        handoff["live_message_id"] = live_msg_id
    handoff["posiciones"] = positions
    handoff["fuente_precio"] = last_source or "SIN_DATOS"
    handoff["ultimo_latido_utc"] = ahora_utc_iso()
    _, sha = save_remote_handoff(handoff, sha, "centinela: iniciar bloque tablero vivo [skip ci]")

    if initial_milestone:
        still_open = [p for p in positions if not p.get("stop_loss_triggered")]
        if not still_open:
            handoff["activo"] = False
            handoff["desactivado_utc"] = ahora_utc_iso()
            save_remote_handoff(handoff, sha, "centinela: posiciones cerradas, apagando [skip ci]")
            tg_send("ℹ️ *BOTCDA CENTINELA FINALIZADO*\nTodas las posiciones en vigilancia fueron atendidas. El Centinela se apaga automáticamente.")
            return

    start_ts = time.time()
    last_heartbeat_ts = start_ts
    last_remote_check_ts = start_ts
    last_peak_sync_ts = start_ts
    last_saved_peaks = {p.get("symbol", ""): float(p.get("highest_price_seen", 0) or 0) for p in positions}

    while (time.time() - start_ts) < MAX_BLOCK_SECONDS:
        loop_t0 = time.time()

        # 1. Verificar cada 15s si BOTCDA cambio a SEGUIMIENTO LOCAL
        if (loop_t0 - last_remote_check_ts) >= REMOTE_CHECK_INTERVAL:
            last_remote_check_ts = loop_t0
            remote, r_sha = fetch_remote_handoff()
            if remote is not None:
                sha = r_sha or sha
                if not remote.get("activo", False):
                    print("[CENTINELA] BOTCDA desactivo seguimiento nube (retorno a LOCAL). Deteniendo al instante.")
                    return

        # 2. Actualizar cotizaciones en vivo cada 3s con cadena multi-fuente anti-bloqueo
        pmap, src = fetch_market_prices(required_symbols)
        if pmap:
            last_price_ok_ts = time.time()
            last_source = src
            if outage_alerted:
                outage_alerted = False
                tg_send(f"✅ *BOTCDA CENTINELA RECONECTADO*\nCotizaciones en vivo restablecidas vía *{src}*.", silent=True)
            for p in positions:
                pr = resolve_price(p, pmap)
                if pr and pr > 0:
                    p["current_price"] = pr
        else:
            outage_elapsed = (time.time() - (last_price_ok_ts if last_price_ok_ts > 0 else start_ts))
            if outage_elapsed >= PRICE_OUTAGE_ALERT_SEC and not outage_alerted:
                outage_alerted = True
                tg_send(
                    f"⚠️ *AVISO CENTINELA BOTCDA — SIN COTIZACIONES FRESCAS*\n"
                    f"📅 {ahora_peru_str()} (GMT-5)\n"
                    f"• Ningún proveedor respondió en los últimos {int(outage_elapsed)}s.\n"
                    f"• El sistema seguirá reintentando automáticamente."
                )

        # 3. Evaluar hitos (SL, proximidad, T1 Breakeven, Trailing, Targets infinitos, DeFi 85%)
        milestone = evaluate_positions(positions)
        stale_now = 0 if last_price_ok_ts > 0 and (time.time() - last_price_ok_ts) < 30 else int(time.time() - (last_price_ok_ts or start_ts))

        if milestone:
            live_msg_id = tg_edit_or_send(live_msg_id, build_live_board_text(positions, interval_sec, heartbeat_sec, last_source, stale_now), silent=True)
            handoff["live_message_id"] = live_msg_id
            handoff["posiciones"] = positions
            handoff["fuente_precio"] = last_source or "SIN_DATOS"
            handoff["ultimo_latido_utc"] = ahora_utc_iso()
            _, sha = save_remote_handoff(handoff, sha, "centinela: actualizar hito posicion [skip ci]")
            last_heartbeat_ts = time.time()
            last_peak_sync_ts = last_heartbeat_ts
            last_saved_peaks = {p.get("symbol", ""): float(p.get("highest_price_seen", 0) or 0) for p in positions}

            still_open = [p for p in positions if not p.get("stop_loss_triggered")]
            if not still_open:
                print("[CENTINELA] Todas las posiciones finalizaron (SL alcanzado). Apagando relevo.")
                handoff["activo"] = False
                handoff["desactivado_utc"] = ahora_utc_iso()
                save_remote_handoff(handoff, sha, "centinela: posiciones cerradas, apagando [skip ci]")
                tg_send("ℹ️ *BOTCDA CENTINELA FINALIZADO*\nTodas las posiciones en vigilancia fueron atendidas. El Centinela se apaga automáticamente.")
                return

        # 3b. Persistir periodicamente nuevos maximos significativos (>= 0.3%) cada 10 min
        if (time.time() - last_peak_sync_ts) >= PEAK_SYNC_INTERVAL:
            peak_jumped = False
            for p in positions:
                sym = p.get("symbol", "")
                cur_h = float(p.get("highest_price_seen", 0) or 0)
                prev_h = last_saved_peaks.get(sym, 0.0)
                if cur_h > prev_h * 1.003:
                    peak_jumped = True
                    break
            if peak_jumped:
                handoff["posiciones"] = positions
                handoff["fuente_precio"] = last_source or "SIN_DATOS"
                handoff["ultimo_latido_utc"] = ahora_utc_iso()
                ok_p, sha = save_remote_handoff(handoff, sha, "centinela: sincronizar maximo alcanzado [skip ci]")
                if ok_p:
                    last_saved_peaks = {p.get("symbol", ""): float(p.get("highest_price_seen", 0) or 0) for p in positions}
            last_peak_sync_ts = time.time()

        # 4. Pulso de vida cada 1 minuto (edita el mensaje del bloque actual sin sonido)
        if (time.time() - last_heartbeat_ts) >= heartbeat_sec:
            live_msg_id = tg_edit_or_send(live_msg_id, build_live_board_text(positions, interval_sec, heartbeat_sec, last_source, stale_now), silent=True)
            handoff["live_message_id"] = live_msg_id
            last_heartbeat_ts = time.time()

        elapsed = time.time() - loop_t0
        sleep_s = max(0.5, interval_sec - elapsed)
        time.sleep(sleep_s)

    # Fin de bloque de 50 min: comprobar si sigue activo antes de auto-relevar
    remote, r_sha = fetch_remote_handoff()
    if remote is not None and not remote.get("activo", False):
        print("[CENTINELA] Relevo cancelado por BOTCDA antes del cierre de bloque.")
        return
    sha = r_sha or sha
    handoff["posiciones"] = positions
    handoff["live_message_id"] = live_msg_id
    handoff["fuente_precio"] = last_source or "SIN_DATOS"
    handoff["ultimo_latido_utc"] = ahora_utc_iso()
    save_remote_handoff(handoff, sha, "centinela: guardar estado antes de relevo [skip ci]")

    if dispatch_next_relay():
        print("[CENTINELA] Auto-relevo disparado con exito para el siguiente bloque de 50 min.")
    else:
        print("[CENTINELA WARN] No se pudo auto-disparar el siguiente bloque. Configura secret BOTCDA_GITHUB_TOKEN en el repo si GitHub restringe GITHUB_TOKEN.")
        tg_send("⚠️ *AVISO CENTINELA BOTCDA*\nFinalizó el bloque de 50 min y no se pudo disparar el auto-relevo automático. Agrega el secret `BOTCDA_GITHUB_TOKEN` en tu repo privado para relevos infinitos continuos.")


if __name__ == "__main__":
    main()
