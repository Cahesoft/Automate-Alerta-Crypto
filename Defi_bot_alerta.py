import time
import os
import sys
import json
import urllib.request
import urllib.error
import requests
from datetime import datetime, timezone, timedelta

def obtener_fecha_hora_peru_str():
    """Retorna la fecha y hora actual en la zona horaria oficial de Perú (GMT-5)."""
    tz_peru = timezone(timedelta(hours=-5))
    return datetime.now(tz_peru).strftime("%d/%m/%Y %H:%M:%S")

def obtener_fecha_peru_str():
    """Retorna la fecha actual en la zona horaria oficial de Perú (GMT-5)."""
    tz_peru = timezone(timedelta(hours=-5))
    return datetime.now(tz_peru).strftime("%d/%m/%Y")


# Configurar salida de terminal en UTF-8 para soportar emojis en Windows
try:
    sys.stdout.reconfigure(encoding='utf-8')
except AttributeError:
    pass

# ======================================================================================
# CONFIGURACIÓN DE CONTACTO Y CREDENCIALES (TELEGRAM BOT API)
# ======================================================================================
DEFAULT_TELEGRAM_BOT_TOKEN = ""
DEFAULT_TELEGRAM_CHAT_ID = ""

DIRECTORIO_BASE = os.path.dirname(os.path.abspath(__file__))
RUTA_ESTADO_LOCAL = os.path.join(DIRECTORIO_BASE, "Defi_estado_alertas.json")

def leer_credenciales():
    """Lee las credenciales de Telegram compartidas"""
    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    
    if token and chat_id:
        return token, chat_id
        
    rutas_posibles = [
        os.path.join(DIRECTORIO_BASE, "telegram_credenciales.txt"),
        os.path.join(DIRECTORIO_BASE, "credenciales_telegram.txt"),
        "telegram_credenciales.txt",
        os.path.join("Negocios Crypto", "telegram_credenciales.txt")
    ]
    
    for ruta in rutas_posibles:
        if os.path.exists(ruta):
            try:
                with open(ruta, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("TELEGRAM_BOT_TOKEN="):
                            token = line.split("=", 1)[1].strip()
                        elif line.startswith("TELEGRAM_CHAT_ID="):
                            chat_id = line.split("=", 1)[1].strip()
                if token and chat_id:
                    return token, chat_id
            except Exception as e:
                print(f"[AVISO] Error leyendo archivo de credenciales {ruta}: {e}")
                
    return token or DEFAULT_TELEGRAM_BOT_TOKEN, chat_id or DEFAULT_TELEGRAM_CHAT_ID

def enviar_alerta_telegram(mensaje):
    """
    Envía alerta instantánea y 100% gratuita a Carlos vía Telegram Bot API.
    Mantiene formato limpio con Markdown y enlaces interactivos.
    Respaldo híbrido: requests con fallback automático a urllib nativo.
    """
    token, chat_id = leer_credenciales()
    if not token or not chat_id:
        print("[INFO] Credenciales de Telegram no configuradas.")
        return False

    texto_limpio = mensaje.strip()
    if len(texto_limpio) > 3950:
        # Particion segura respetando limite de 4096 caracteres de Telegram Bot API
        bloques, actual = [], ""
        for linea in texto_limpio.split("\n"):
            if len(actual) + len(linea) + 1 > 3900:
                if actual:
                    bloques.append(actual)
                actual = linea
            else:
                actual = (actual + "\n" + linea) if actual else linea
        if actual:
            bloques.append(actual)
        ok_all = True
        for b in bloques:
            if not enviar_alerta_telegram(b):
                ok_all = False
        return ok_all

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": texto_limpio,
        "parse_mode": "Markdown",
        "disable_web_page_preview": False
    }
    
    # 1. Intento principal con requests
    try:
        try:
            import requests
            resp = requests.post(url, json=payload, timeout=10)
            data = resp.json()
            if resp.status_code == 200 and data.get("ok"):
                print(f"✅ Alerta DeFi entregada exitosamente a Telegram (Chat ID: {chat_id}).")
                return True
            else:
                payload.pop("parse_mode", None)
                resp_fallback = requests.post(url, json=payload, timeout=10)
                if resp_fallback.status_code == 200 and resp_fallback.json().get("ok"):
                    print(f"✅ Alerta DeFi entregada a Telegram (Modo seguro texto plano).")
                    return True
        except ImportError:
            pass
    except Exception as e:
        print(f"⚠️ [Requests]: {e}. Intentando respaldo nativo urllib...")

    # 2. Respaldo nativo garantizado con urllib (estándar de Python)
    try:
        data_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data_bytes, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as response:
            res_json = json.loads(response.read().decode("utf-8"))
            if res_json.get("ok"):
                print(f"✅ Alerta DeFi entregada exitosamente a Telegram (Respaldo nativo urllib).")
                return True
            else:
                payload.pop("parse_mode", None)
                data_bytes = json.dumps(payload).encode("utf-8")
                req2 = urllib.request.Request(url, data=data_bytes, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req2, timeout=10) as resp2:
                    res_json2 = json.loads(resp2.read().decode("utf-8"))
                    if res_json2.get("ok"):
                        print(f"✅ Alerta DeFi entregada a Telegram (Respaldo plano urllib).")
                        return True
    except Exception as e:
        print(f"❌ Error de conexión con Telegram: {e}")
        return False
    return False
# Alias de compatibilidad total
enviar_alerta_whatsapp = enviar_alerta_telegram

# ======================================================================================
# GESTIÓN DE ESTADO Y PERSISTENCIA ANTI-SPAM
# ======================================================================================

def cargar_estado():
    """Carga el estado local/nube de alertas DeFi enviadas para control anti-spam"""
    rutas_posibles = [
        RUTA_ESTADO_LOCAL,
        os.path.join(DIRECTORIO_BASE, "Defi_estado_alertas.json"),
        "Defi_estado_alertas.json",
        os.path.join("Negocios Crypto", "Defi_estado_alertas.json")
    ]
    for r in rutas_posibles:
        if os.path.exists(r):
            try:
                with open(r, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        if "pools_alertados" not in data:
                            data["pools_alertados"] = {}
                        return data
            except Exception:
                pass
    return {"ultima_alerta_enviada": None, "pools_alertados": {}, "ultima_actualizacion": None}

def guardar_estado(estado):
    """Guarda el archivo Defi_estado_alertas.json para persistencia entre ejecuciones en todas las rutas"""
    estado["ultima_actualizacion"] = obtener_fecha_hora_peru_str()
    rutas_posibles = [
        RUTA_ESTADO_LOCAL,
        os.path.join(DIRECTORIO_BASE, "Defi_estado_alertas.json"),
        "Defi_estado_alertas.json",
        os.path.join("Negocios Crypto", "Defi_estado_alertas.json")
    ]
    rutas_unicas = []
    for r in rutas_posibles:
        r_abs = os.path.abspath(r)
        if r_abs not in rutas_unicas:
            rutas_unicas.append(r_abs)

    for r in rutas_unicas:
        try:
            d = os.path.dirname(r)
            if d and not os.path.exists(d):
                continue
            with open(r, "w", encoding="utf-8") as f:
                json.dump(estado, f, indent=4, ensure_ascii=False)
            print(f"[OK] Estado DeFi guardado exitosamente en: {r}")
        except Exception as e:
            print(f"[AVISO] No se pudo guardar Defi_estado_alertas.json en {r}: {e}")

# ======================================================================================
# PROTOCOLOS AUDITADOS Y ENLACES OFICIALES
# ======================================================================================

PROTOCOLOS_AUDITADOS = {
    # Solana (Conectar Phantom)
    "orca": {"nombre": "Orca Whirlpools", "dex_label": "Orca", "tier": "Tier-1", "web": "https://www.orca.so/pools", "billetera": "Phantom", "btn": "🔗 Abrir en Orca"},
    "orca-dex": {"nombre": "Orca Whirlpools", "dex_label": "Orca", "tier": "Tier-1", "web": "https://www.orca.so/pools", "billetera": "Phantom", "btn": "🔗 Abrir en Orca"},
    "kamino-liquidity": {"nombre": "Kamino Liquidity", "dex_label": "Kamino", "tier": "Tier-1", "web": "https://app.kamino.finance", "billetera": "Phantom", "btn": "🔗 Abrir en Kamino"},
    "kamino-lend": {"nombre": "Kamino Lend", "dex_label": "Kamino", "tier": "Tier-1", "web": "https://app.kamino.finance", "billetera": "Phantom", "btn": "🔗 Abrir en Kamino"},
    "raydium": {"nombre": "Raydium AMM", "dex_label": "Raydium", "tier": "Tier-1", "web": "https://raydium.io/liquidity/pools/", "billetera": "Phantom", "btn": "🔗 Abrir en Raydium"},
    "raydium-clmm": {"nombre": "Raydium CLMM", "dex_label": "Raydium", "tier": "Tier-1", "web": "https://raydium.io/clmm/pools/", "billetera": "Phantom", "btn": "🔗 Abrir en Raydium"},
    "meteora": {"nombre": "Meteora DLMM", "dex_label": "Meteora", "tier": "Tier-1", "web": "https://meteora.ag", "billetera": "Phantom", "btn": "🔗 Abrir en Meteora"},
    "meteora-dlmm": {"nombre": "Meteora DLMM", "dex_label": "Meteora", "tier": "Tier-1", "web": "https://meteora.ag", "billetera": "Phantom", "btn": "🔗 Abrir en Meteora"},
    "jito": {"nombre": "Jito Staking", "dex_label": "Jito", "tier": "Tier-1", "web": "https://www.jito.network/staking/", "billetera": "Phantom", "btn": "🔗 Abrir en Jito"},
    
    # EVM / Base / Arbitrum / Ethereum (Conectar Rabby)
    "aerodrome-slipstream": {"nombre": "Aerodrome Slipstream", "dex_label": "Aerodrome", "tier": "Tier-1", "web": "https://aerodrome.finance/liquidity", "billetera": "Rabby", "btn": "🔗 Aerodrome Slipstream"},
    "aerodrome-v1": {"nombre": "Aerodrome V1", "dex_label": "Aerodrome", "tier": "Tier-1", "web": "https://aerodrome.finance/liquidity", "billetera": "Rabby", "btn": "🔗 Aerodrome Slipstream"},
    "uniswap-v3": {"nombre": "Uniswap V3", "dex_label": "Uniswap", "tier": "Tier-1", "web": "https://app.uniswap.org/explore/pools", "billetera": "Rabby", "btn": "🔗 Uniswap V3"},
    "uniswap-v2": {"nombre": "Uniswap V2", "dex_label": "Uniswap", "tier": "Tier-2", "web": "https://app.uniswap.org", "billetera": "Rabby", "btn": "🔗 Uniswap V2"},
    "camelot-v3": {"nombre": "Camelot V3", "dex_label": "Camelot", "tier": "Tier-1", "web": "https://app.camelot.exchange/pools", "billetera": "Rabby", "btn": "🔗 Camelot DEX"},
    "camelot": {"nombre": "Camelot DEX", "dex_label": "Camelot", "tier": "Tier-1", "web": "https://app.camelot.exchange/pools", "billetera": "Rabby", "btn": "🔗 Camelot DEX"},
    "aave-v3": {"nombre": "Aave V3", "dex_label": "Aave", "tier": "Tier-1", "web": "https://app.aave.com", "billetera": "Rabby", "btn": "🔗 Abrir en Aave"},
    "curve-dex": {"nombre": "Curve Finance", "dex_label": "Curve", "tier": "Tier-1", "web": "https://curve.fi", "billetera": "Rabby", "btn": "🔗 Abrir en Curve"},
    "pancakeswap-v3": {"nombre": "PancakeSwap V3", "dex_label": "PancakeSwap", "tier": "Tier-1", "web": "https://pancakeswap.finance/pools", "billetera": "Rabby", "btn": "🔗 Abrir en PancakeSwap"}
}

def obtener_meta_protocolo(project_key):
    """Devuelve metadatos limpios, tier y enlace oficial del protocolo"""
    p_lower = str(project_key).lower().strip()
    for key, meta in PROTOCOLOS_AUDITADOS.items():
        if key in p_lower or p_lower in key:
            return meta
    return {
        "nombre": project_key.capitalize(),
        "dex_label": project_key.capitalize(),
        "tier": "General",
        "web": f"https://defillama.com/yields",
        "billetera": "Rabby / Phantom",
        "btn": "🔗 Abrir Pool"
    }

# ======================================================================================
# MOTOR DE PRECIOS EN VIVO PARA TOKENS DEFI
# ======================================================================================

def obtener_diccionario_precios(pools_raw=None):
    """Descarga cotizaciones de mercado en tiempo real (Binance + DeFiLlama Coins API)"""
    precios = {
        "USDC": 1.0, "USDT": 1.0, "DAI": 1.0, "USDS": 1.0, "SUSDS": 1.0, 
        "PYUSD": 1.0, "USDG": 1.0, "FRAX": 1.0, "LUSD": 1.0, "CRVUSD": 1.0, "GHO": 1.0
    }
    
    # 1. Cotizaciones desde Binance API
    try:
        req = urllib.request.Request(
            'https://api.binance.com/api/v3/ticker/price',
            headers={"User-Agent": "Mozilla/5.0"}
        )
        with urllib.request.urlopen(req, timeout=5) as res:
            data = json.loads(res.read().decode('utf-8'))
            for item in data:
                s = item.get('symbol', '')
                if s.endswith('USDT'):
                    base = s[:-4]
                    precios[base] = float(item.get('price', 0.0))
    except Exception:
        pass

    # Mapeo de tokens derivados
    if "ETH" in precios:
        precios["WETH"] = precios["ETH"]
        precios["STETH"] = precios["ETH"]
        precios["WSTETH"] = precios["ETH"] * 1.15
        precios["WEETH"] = precios["ETH"]
        precios["EZETH"] = precios["ETH"]
    if "BTC" in precios:
        precios["WBTC"] = precios["BTC"]
        precios["CBBTC"] = precios["BTC"]
        precios["TBTC"] = precios["BTC"]
    if "SOL" in precios:
        precios["WSOL"] = precios["SOL"]
        precios["JITOSOL"] = precios["SOL"] * 1.08
        precios["MSOL"] = precios["SOL"] * 1.12
        precios["BSOL"] = precios["SOL"]

    # 2. Cotizaciones on-chain desde DeFiLlama Coins API para tokens no listados en Binance (ej. POD, AERO, memecoins)
    if pools_raw:
        try:
            SUPPORTED_CHAINS = {'ethereum', 'base', 'arbitrum', 'solana', 'bsc', 'polygon', 'optimism', 'avax'}
            
            # Priorizar los pools candidatos de mayor volumen y liquidez
            top_candidates = [p for p in pools_raw if float(p.get('tvlUsd') or 0.0) >= 50_000]
            top_candidates.sort(key=lambda x: (float(x.get('tvlUsd') or 0.0) >= 100_000, float(x.get('apy') or 0.0)), reverse=True)
            top_candidates = top_candidates[:250]

            coin_keys = []
            for p in top_candidates:
                ch = str(p.get('chain', '')).strip().lower().replace(' ', '-')
                if ch == 'avalanche':
                    ch = 'avax'
                if ch not in SUPPORTED_CHAINS:
                    continue
                for u in (p.get('underlyingTokens') or []):
                    if u and isinstance(u, str) and u != '0x0000000000000000000000000000000000000000':
                        coin_keys.append(f"{ch}:{u.strip().lower()}")
            
            unique_keys = list(set(coin_keys))
            # Consultar en lotes de 50 tokens
            for i in range(0, min(len(unique_keys), 250), 50):
                chunk = unique_keys[i:i+50]
                url_llama_coins = "https://coins.llama.fi/prices/current/" + ",".join(chunk)
                try:
                    req_c = urllib.request.Request(url_llama_coins, headers={'User-Agent': 'Mozilla/5.0'})
                    with urllib.request.urlopen(req_c, timeout=6) as res_c:
                        c_data = json.loads(res_c.read().decode('utf-8')).get('coins', {})
                        for coin_id, coin_info in c_data.items():
                            sym = str(coin_info.get('symbol', '')).strip().upper()
                            pr = float(coin_info.get('price', 0.0))
                            if pr > 0:
                                precios[coin_id] = pr
                                if sym:
                                    precios[sym] = pr
                except Exception:
                    pass
        except Exception:
            pass

    return precios

def estimar_precio_token(simbolo, dict_precios, pool_raw=None):
    """Obtiene el precio de cotización unitario en USD del activo principal o volátil del par"""
    partes = [p.strip().upper() for p in str(simbolo).replace("/", "-").replace("_", "-").split("-") if p.strip()]
    if not partes:
        return 1.0
    
    stables = {"USDC", "USDT", "DAI", "USDS", "SUSDS", "PYUSD", "USDG", "FRAX", "LUSD", "CRVUSD", "GHO"}
    tokens_no_estables = [p for p in partes if p not in stables]
    token_target = tokens_no_estables[0] if tokens_no_estables else partes[0]
    
    # 1. Buscar directamente por símbolo del token objetivo
    if token_target in dict_precios:
        return dict_precios[token_target]
        
    # 2. Buscar en underlyingTokens por address ignorando stables
    if pool_raw:
        chain = str(pool_raw.get('chain', '')).strip().lower().replace(' ', '-')
        if chain == 'avalanche':
            chain = 'avax'
        underlying = pool_raw.get('underlyingTokens') or []
        for u in underlying:
            if u and isinstance(u, str):
                key = f"{chain}:{u.strip().lower()}"
                if key in dict_precios:
                    p_val = dict_precios[key]
                    if abs(p_val - 1.0) > 0.005:
                        return p_val
                        
    # 3. Fallback a cualquier token del par
    for p in partes:
        if p in dict_precios:
            return dict_precios[p]
            
    return None

# ======================================================================================
# UNIVERSO DE ACTIVOS INSTITUCIONALES VERIFICADOS (TIER-1 / TIER-2 WEB3)
# ======================================================================================
# Solo los pools cuyos tokens pertenezcan a este universo verificado pueden calificar
# para DEFI INFINITO, DEFI EXPONENCIAL o DEPOSITAR. Cualquier memecoin/microcap queda vetado.

TOKENS_TIER1_BLUECHIP = {
    # Bitcoin y Derivados Institucionales
    "BTC", "WBTC", "CBBTC", "TBTC", "FBTC", "EBTC", "LBTC",
    # Ethereum y Liquid Staking / Restaking (LST/LRT)
    "ETH", "WETH", "STETH", "WSTETH", "WEETH", "EZETH", "RETH", "CBETH", "SFRXETH", "MSETH", "RSETH", "EETH",
    # Solana y Liquid Staking Tokens (LST)
    "SOL", "WSOL", "JITOSOL", "MSOL", "BSOL", "INF", "JUPSOL", "LST", "DSOL", "BGSOL",
    # Stablecoins Auditadas y Dólares Sintéticos
    "USDC", "USDT", "DAI", "USDS", "SUSDS", "PYUSD", "USDG", "FRAX", "LUSD", "CRVUSD", "GHO", "USDD", "USDE", "SUSDE",
    # Gobernanza DeFi Líder y Ecosistemas Web3 Tier-1
    "AERO", "UNI", "AAVE", "LINK", "MKR", "ARB", "OP", "RAY", "ORCA", "LDO", "PENDLE", "CRV", "JUP", "SNX", "COMP", 
    "AVAX", "BNB", "POL", "MATIC", "NEAR", "SUI", "APT", "FTM", "SONIC", "SEI", "INJ", "TIA", "ATOM"
}

def clasificar_seguridad_par_tokens(simbolo):
    """
    Evalúa la seguridad y respaldo intrínseco de los tokens del par:
    - Retorna 'TIER1_VERIFICADO', True si TODOS los tokens son Blue-Chips / Stablecoins auditadas.
    - Retorna 'TIER3_MEMECOIN_RIESGO', False si contiene tokens especulativos, desconocidos o sin respaldo.
    """
    partes = [p.strip().upper() for p in str(simbolo).replace("/", "-").replace("_", "-").split("-") if p.strip()]
    if not partes:
        return "TIER3_MEMECOIN_RIESGO", False
        
    es_tier1 = all(p in TOKENS_TIER1_BLUECHIP for p in partes)
    if es_tier1:
        return "TIER1_VERIFICADO", True
        
    return "TIER3_MEMECOIN_RIESGO", False

# ======================================================================================
# MOTOR CUANTITATIVO: LOS 5 PILARES MAESTROS DEFINITIVOS DE DEFI INSTITUCIONAL
# ======================================================================================

def calcular_score_y_diagnostico_defi(pool):
    """
    Evalúa el pool contra los 5 Pilares Maestros de DeFi Institucional (Estándar AMM & Paradigm):
    - Pilar 1: Calidad y Respaldo Institucional del Activo (Token Tier & Smart Contract) [Max 25 pts + VETO]
    - Pilar 2: Profundidad de Liquidez Real y Anti-Drenaje (TVL >= $100K - $1M+) [Max 25 pts]
    - Pilar 3: Eficiencia de Capital y Volumen Orgánico Sostenible (Ratio Vol/TVL) [Max 20 pts]
    - Pilar 4: Protocolo DEX Auditado Tier-1 (Orca, Aerodrome, Uniswap, Kamino, Camelot) [Max 15 pts]
    - Pilar 5: Matriz de Control de Riesgo de Pérdida Impermanente y Real Yield (IL Matrix) [Max 15 pts]
    """
    tvl = float(pool.get('tvlUsd') or 0.0)
    apy = float(pool.get('apy') or 0.0)
    apy_base = float(pool.get('apyBase') or 0.0)
    vol_1d = float(pool.get('volumeUsd1d') or 0.0)
    il_risk = str(pool.get('ilRisk') or 'yes').lower()
    is_stable = bool(pool.get('stablecoin', False))
    exposure = str(pool.get('exposure') or 'multi').lower()
    project = str(pool.get('project') or '').lower()
    symbol = str(pool.get('symbol') or '').strip().upper()
    
    tier_token, es_verificado = clasificar_seguridad_par_tokens(symbol)
    score = 0
    
    # 1. Pilar 1: Calidad y Respaldo Institucional del Activo (Max 25 pts + VETO MEMECOIN)
    if es_verificado:
        score += 25
    else:
        # VETO: Memecoins y tokens sin auditoría no reciben puntos y quedan descalificados
        score += 0

    # 2. Pilar 2: Profundidad de Liquidez Real ($TVL Institucional) (Max 25 pts)
    if tvl >= 5_000_000:
        score += 25
    elif tvl >= 1_000_000:
        score += 22
    elif tvl >= 500_000:
        score += 18
    elif tvl >= 250_000:
        score += 14
    elif tvl >= 100_000:
        score += 10
    else:
        score += 2

    # 3. Pilar 3: Eficiencia de Capital y Volumen Orgánico Sostenible (Max 20 pts)
    ratio_vol_liq = (vol_1d / tvl) if (vol_1d > 0 and tvl > 0) else 0.0
    if 0.1 <= ratio_vol_liq <= 1.5:
        score += 20
    elif 1.5 < ratio_vol_liq <= 3.0:
        score += 16
    elif 0.02 <= ratio_vol_liq < 0.1:
        score += 12
    elif ratio_vol_liq > 3.0 and es_verificado:
        score += 15
    else:
        score += 5

    # 4. Pilar 4: Protocolo DEX Auditado Tier-1 (Max 15 pts)
    meta_proto = obtener_meta_protocolo(project)
    if meta_proto.get('tier') == "Tier-1":
        score += 15
    elif meta_proto.get('tier') == "Tier-2":
        score += 10
    else:
        score += 4

    # 5. Pilar 5: Matriz de Control de Riesgo IL y Calidad del Rendimiento (Max 15 pts)
    if is_stable or il_risk == 'no' or exposure == 'single':
        score += 15
    elif es_verificado and tvl >= 500_000:
        score += 12
    elif es_verificado and tvl >= 100_000:
        score += 10
    else:
        score += 2

    # Diagnóstico Cuantitativo
    if not es_verificado:
        diagnostico = "⚠️ Volatilidad Asimétrica No Acotada / Riesgo Crítico IL"
        accion = "🔴 ALTO RIESGO IL / VOLATILIDAD NO ACOTADA (NO DEPOSITAR)"
        prioridad_semaforo = 1
        color_tag = "RED"
        tipo_riesgo = "💀 CRÍTICO (Divergencia de Precios / LVR Extremo)"
        score = min(score, 45)  # Cap de score para descartar
        es_infinito = False
        es_exponencial = False
    else:
        if is_stable:
            diagnostico = "🛡️ Rendimiento Dólares / Cero IL"
            tipo_riesgo = "🛡️ NULO (Dólares Estables)"
        elif apy_base >= 25.0 and (apy_base / max(apy, 0.001)) >= 0.5:
            diagnostico = "💎 Real Yield Orgánico Dominante"
            tipo_riesgo = "⚖️ BAJO / CONTROLADO (Blue-Chip)"
        elif ratio_vol_liq >= 1.0 and apy >= 50.0:
            diagnostico = "🔥 Alta Rotación de Swaps Institucional"
            tipo_riesgo = "⚖️ MODERADO (Pérdida Impermanente)"
        elif tvl >= 5_000_000:
            diagnostico = "🏛️ Liquidez Institucional Profunda"
            tipo_riesgo = "⚖️ BAJO (Alta Profundidad)"
        elif apy >= 25.0:
            diagnostico = "📈 Rendimiento Óptimo Equilibrado"
            tipo_riesgo = "⚖️ MODERADO (Pérdida Impermanente)"
        else:
            diagnostico = "⚖️ Pool Estable en Consolidación"
            tipo_riesgo = "⚖️ BAJO / MODERADO"

        # Jerarquía estricta del Semáforo para activos verificados (Alineado al estándar Score >= 88)
        es_infinito = (score >= 88 and apy >= 45.0 and tvl >= 500_000)
        es_exponencial = ((not es_infinito) and score >= 80 and apy >= 18.0 and tvl >= 300_000)

        if es_infinito:
            accion = "🔮 DEFI INFINITO"
            prioridad_semaforo = 5
            color_tag = "PURPLE"
        elif es_exponencial:
            accion = "💎 DEFI EXPONENCIAL"
            prioridad_semaforo = 4
            color_tag = "CYAN"
        elif score >= 70:
            accion = "🟢 DEPOSITAR"
            prioridad_semaforo = 3
            color_tag = "GREEN"
        elif score >= 55:
            accion = "🟡 OBSERVAR"
            prioridad_semaforo = 2
            color_tag = "AMBER"
        else:
            accion = "🔴 ALTO RIESGO IL"
            prioridad_semaforo = 1
            color_tag = "RED"

    return {
        "score": score,
        "accion": accion,
        "prioridad_semaforo": prioridad_semaforo,
        "color_tag": color_tag,
        "tipo_riesgo": tipo_riesgo,
        "diagnostico": diagnostico,
        "es_infinito": es_infinito,
        "es_exponencial": es_exponencial,
        "es_verificado": es_verificado
    }

# ======================================================================================
# EXTRACCIÓN Y PROCESAMIENTO DE DATOS EN VIVO (DEFILLAMA YIELDS API)
# ======================================================================================

def obtener_datos_defillama_yields():
    """Descarga en tiempo real los pools desde la API oficial de DeFiLlama"""
    url = "https://yields.llama.fi/pools"
    print(" 📡 Conectando con la API Oficial de DeFiLlama Yields...")
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }
        )
        with urllib.request.urlopen(req, timeout=15) as response:
            raw_data = response.read().decode('utf-8')
            json_data = json.loads(raw_data)
            pools = json_data.get('data', [])
            print(f" ✅ Base de datos descargada con éxito: {len(pools):,} pools analizados en vivo.\n")
            return pools
    except Exception as e:
        print(f" [ERROR] No se pudo conectar a DeFiLlama: {e}")
        return []

def procesar_pools_defi(pools_raw):
    """Estructura y califica cada pool según los 5 Pilares Maestros incorporando precios en USD"""
    procesados = []
    dict_precios = obtener_diccionario_precios(pools_raw)
    
    for p in pools_raw:
        tvl = float(p.get('tvlUsd') or 0.0)
        apy = float(p.get('apy') or 0.0)
        chain = str(p.get('chain') or '').strip()
        project = str(p.get('project') or '').strip()
        symbol = str(p.get('symbol') or '').strip().upper()
        pool_id = str(p.get('pool') or '')
        vol_1d = float(p.get('volumeUsd1d') or 0.0)
        
        # Filtro de calidad: Liquidez mínima $50k y APY realista
        if tvl < 50_000 or apy <= 0.0 or apy > 50_000:
            continue
            
        evaluacion = calcular_score_y_diagnostico_defi(p)
        meta_proto = obtener_meta_protocolo(project)
        precio_token = estimar_precio_token(symbol, dict_precios, p)
        
        url_defillama = f"https://defillama.com/yields/pool/{pool_id}" if pool_id else "https://defillama.com/yields"
        url_protocolo = meta_proto.get("web", url_defillama)
        btn_label = meta_proto.get("btn", "🔗 Abrir Pool")
        
        ratio_vol_liq = (vol_1d / tvl) if (vol_1d > 0 and tvl > 0) else 0.0
        
        item = {
            "pool_id": pool_id,
            "simbolo": symbol,
            "precio_token": precio_token,
            "proyecto_key": project,
            "proyecto_nombre": meta_proto.get("nombre", project),
            "dex_label": meta_proto.get("dex_label", project),
            "tier": meta_proto.get("tier", "General"),
            "billetera": meta_proto.get("billetera", "Phantom / Rabby"),
            "btn_label": btn_label,
            "red": chain,
            "tvl": tvl,
            "vol_24h": vol_1d,
            "ratio_vol_liq": ratio_vol_liq,
            "apy": apy,
            "apy_base": float(p.get('apyBase') or 0.0),
            "apy_reward": float(p.get('apyReward') or 0.0),
            "apy_7d": float(p.get('apyPct7D') or 0.0),
            "es_estable": bool(p.get('stablecoin', False)),
            "score": evaluacion["score"],
            "accion": evaluacion["accion"],
            "prioridad_semaforo": evaluacion["prioridad_semaforo"],
            "color_tag": evaluacion["color_tag"],
            "tipo_riesgo": evaluacion["tipo_riesgo"],
            "diagnostico": evaluacion["diagnostico"],
            "es_infinito": evaluacion["es_infinito"],
            "es_exponencial": evaluacion["es_exponencial"],
            "es_verificado": evaluacion["es_verificado"],
            "url_protocolo": url_protocolo,
            "url_defillama": url_defillama
        }
        procesados.append(item)
        
    return procesados

# ======================================================================================
# GENERADOR DE REPORTE EXCEL GERENCIAL DE DEFI (OPENPYXL)
# ======================================================================================

def guardar_reporte_excel_seguro(wb, nombre_archivo):
    """Guarda el libro Excel en el Escritorio de Carlos en Windows o en el workspace"""
    home = os.path.expanduser("~")
    posibles_escritorios = [
        os.path.join(home, "Desktop"),
        os.path.join(home, "OneDrive", "Desktop"),
        os.path.join(home, "Escritorio"),
        os.path.join(home, "OneDrive", "Escritorio")
    ]
    
    ruta_destino = None
    es_escritorio = False
    
    if os.environ.get("GITHUB_ACTIONS") != "true":
        for d in posibles_escritorios:
            if os.path.isdir(d):
                ruta_destino = os.path.join(d, nombre_archivo)
                es_escritorio = True
                break
                
    if not ruta_destino:
        ruta_destino = os.path.join(DIRECTORIO_BASE, nombre_archivo)
        es_escritorio = False
        
    try:
        wb.save(ruta_destino)
        if es_escritorio:
            print(f"\n 📊 [EXCEL DEFI GERENCIAL GENERADO EN ESCRITORIO]\n 📁 Ruta: {ruta_destino}")
        else:
            print(f"\n 📊 [REPORTE EXCEL DEFI GUARDADO CON ÉXITO]\n 📁 Ruta: {ruta_destino}")
        return ruta_destino
    except PermissionError:
        base_dir = os.path.dirname(ruta_destino) if ruta_destino else DIRECTORIO_BASE
        ruta_alt = os.path.join(base_dir, f"Copia_{nombre_archivo}")
        try:
            wb.save(ruta_alt)
            print(f"\n ⚠️ [AVISO] El Excel principal estaba abierto. Se guardó copia en: {ruta_alt}")
            return ruta_alt
        except Exception:
            return None
    except Exception as e:
        print(f"\n ⚠️ [AVISO] No se pudo guardar el reporte Excel: {e}")
        return None

def exportar_reporte_excel_defi(pools_procesados):
    """
    Genera el libro Excel con presentación ejecutiva para Directorio de Finanzas Descentralizadas.
    Hojas:
    1. 📖 Leyenda DeFi (Diccionario de Métricas y los 5 Pilares Maestros en Segoe UI 10)
    2. 🌟 Top 30 DeFi General (Mayor Semáforo y APY con Precio USD y navegación interactiva)
    3. ⚡ Solana DeFi (Orca & Kamino) (Columnas dedicadas: Enlace Orca, Enlace Kamino, Enlace Raydium)
    4. 💎 EVM DeFi (Base & Arbitrum) (Columnas dedicadas: Enlace Aerodrome, Enlace Uniswap, Enlace Camelot)
    """
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("[AVISO] openpyxl no está instalado. No se pudo generar el reporte Excel.")
        return None

    if not pools_procesados:
        return None

    wb = openpyxl.Workbook()
    
    # -------------------------------------------------------------
    # TIPOGRAFÍA Y ESTILOS VISUALES
    # -------------------------------------------------------------
    font_title = Font(name="Segoe UI", size=13, bold=True, color="FFFFFF")
    font_sec_hdr = Font(name="Segoe UI", size=10.5, bold=True, color="FFFFFF")
    font_tbl_hdr = Font(name="Segoe UI", size=9.5, bold=True, color="FFFFFF")
    
    font_data = Font(name="Segoe UI", size=9, color="0F172A")
    font_data_bold = Font(name="Segoe UI", size=9, bold=True, color="0F172A")
    
    font_leyenda_data = Font(name="Segoe UI", size=10, color="0F172A")
    font_leyenda_bold = Font(name="Segoe UI", size=10, bold=True, color="0F172A")
    
    font_link = Font(name="Segoe UI", size=8.5, color="2563EB", underline="single", bold=True)
    font_nav_link = Font(name="Segoe UI", size=9, color="7C3AED", underline="single", bold=True)
    
    fill_navy = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")     # Slate 900
    fill_slate = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")    # Slate 800
    fill_section = PatternFill(start_color="334155", end_color="334155", fill_type="solid")  # Slate 700
    fill_zebra_1 = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
    fill_zebra_2 = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    # Colores Semáforo y Acciones
    fill_buy_purple = PatternFill(start_color="F3E8FF", end_color="F3E8FF", fill_type="solid")
    font_buy_purple = Font(name="Segoe UI", size=9.5, bold=True, color="6B21A8")

    fill_buy_cyan = PatternFill(start_color="CFFAFE", end_color="CFFAFE", fill_type="solid")
    font_buy_cyan = Font(name="Segoe UI", size=9.5, bold=True, color="0891B2")

    fill_buy_green = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
    font_buy_green = Font(name="Segoe UI", size=9.5, bold=True, color="166534")

    fill_wait_amber = PatternFill(start_color="FEF9C3", end_color="FEF9C3", fill_type="solid")
    font_wait_amber = Font(name="Segoe UI", size=9.5, bold=True, color="854D0E")

    fill_no_red = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
    font_no_red = Font(name="Segoe UI", size=9.5, bold=True, color="991B1B")

    thin_border_side = Side(border_style="thin", color="E2E8F0")
    thin_border = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

    TITULO_HOJA_SOLANA = "⚡ Solana DeFi (Orca & Kamino)"
    TITULO_HOJA_EVM = "💎 EVM DeFi (Base & Arbitrum)"

    # -------------------------------------------------------------
    # HOJA 0: LEYENDA Y LOS 5 PILARES MAESTROS DE DEFI
    # -------------------------------------------------------------
    ws0 = wb.active
    ws0.title = "📖 Leyenda DeFi"
    ws0.views.sheetView[0].showGridLines = True

    ws0.merge_cells("A1:D1")
    c_title = ws0["A1"]
    c_title.value = "📖 GUÍA EJECUTIVA, LOS 5 PILARES MAESTROS Y DICCIONARIO DEFI"
    c_title.font = font_title
    c_title.fill = fill_navy
    c_title.alignment = Alignment(horizontal="center", vertical="center")
    ws0.row_dimensions[1].height = 34

    ws0.merge_cells("A2:D2")
    c_sub = ws0["A2"]
    c_sub.value = "Estándar de Finanzas Descentralizadas basado en Modelos AMM Institucionales (Uniswap V3/V4, Orca Whirlpools, Paradigm & DeFiLlama)."
    c_sub.font = Font(name="Segoe UI", size=9.5, bold=True, italic=True, color="334155")
    c_sub.alignment = Alignment(horizontal="center", vertical="center")
    ws0.row_dimensions[2].height = 22

    ws0.column_dimensions["A"].width = 28
    ws0.column_dimensions["B"].width = 22
    ws0.column_dimensions["C"].width = 48
    ws0.column_dimensions["D"].width = 68

    l_headers = [
        ("Métrica / Concepto", Alignment(horizontal="left", vertical="center")),
        ("Módulo / Ubicación", Alignment(horizontal="center", vertical="center")),
        ("Definición Ejecutiva", Alignment(horizontal="left", vertical="center")),
        ("Regla Operativa y Gestión de Riesgo", Alignment(horizontal="left", vertical="center"))
    ]
    ws0.row_dimensions[4].height = 26
    for col_idx, (h_text, align) in enumerate(l_headers, 1):
        c = ws0.cell(row=4, column=col_idx)
        c.value = h_text
        c.font = font_tbl_hdr
        c.fill = fill_slate
        c.alignment = align
        c.border = thin_border

    items_leyenda = [
        ("SECCIÓN: 1. LOS 5 PILARES MAESTROS DE DEFI INSTITUCIONAL (ESTÁNDAR AMM & PARADIGM)", "", "", "", "HEADER"),
        ("🏛️ Pilar 1: Respaldo y Profundidad de Mercado del Activo", "Pilares DeFi", "Ambos tokens deben contar con liquidez spot institucional y respaldo probado (Bitcoin, Ethereum, Solana, Top DeFi, Stablecoins).", "Filtrado Cuantitativo: Tokens de micro-capitalización sin mercado spot global quedan descalificados por falta de ancla fundamental.", "ROW"),
        ("📊 Pilar 2: Profundidad de Liquidez Real ($TVL Institucional)", "Pilares DeFi", "Total de fondos bloqueados reales en el pool ($TVL).", "Mínimo $100K a $1M+ para mitigar deslizamiento (slippage) y asegurar profundidad de mercado institucional.", "ROW"),
        ("🔥 Pilar 3: Eficiencia de Capital y Calidad del Flujo de Volumen", "Pilares DeFi", "Ratio Volumen 24h vs Liquidez del pool.", "Valida comisiones orgánicas constantes por swaps y penaliza flujo tóxico / anomalías especulativas de un solo día.", "ROW"),
        ("🛡️ Pilar 4: Protocolo DEX Auditado Tier-1", "Pilares DeFi", "Auditorías formales de contratos inteligentes (Orca, Aerodrome, Uniswap, Kamino, Camelot).", "Garantía de código verificado para proteger el capital contra vulnerabilidades y drenadores de liquidez.", "ROW"),
        ("💎 Pilar 5: Matriz de Control de Riesgo de Pérdida Impermanente (LVR Matrix)", "Pilares DeFi", "Evaluación de la divergencia de precios bajo el modelo LVR (Loss-Versus-Rebalancing) de Uniswap V3/Paradigm.", "Pares estables y LSTs tienen 0% IL; pares con volatilidad extrema sufren LVR que destruye el rendimiento y se clasifican en Riesgo Crítico.", "ROW"),

        ("SECCIÓN: 2. APY PASIVO VS APY EN RANGO CONCENTRADO (ORCA / AERODROME)", "", "", "", "HEADER"),
        ("APY Pasivo (Automático / Bóveda)", "Conceptos DeFi", "Tasa anualizada calculada con liquidez distribuida en rango completo.", "Rendimiento automático sin necesidad de ajustar rangos manualmente (Kamino Vaults).", "ROW"),
        ("APY Activo (Rango Concentrado)", "Conceptos DeFi", "Rendimiento multiplicado al fijar un rango de precios estrecho en Orca Whirlpools o Aerodrome.", "Permite multiplicar el APY efectivo (ej. 5x a 20x) mientras el precio oscile dentro del rango configurado.", "ROW"),
        ("Precio Activo ($ USD)", "Conceptos DeFi", "Cotización de mercado en tiempo real en dólares del token principal del par.", "Permite conocer el valor unitario de la moneda para calcular la inversión y planificar rangos.", "ROW"),

        ("SECCIÓN: 3. SEMÁFORO DE ACCIÓN Y JERARQUÍA DE DECISIÓN", "", "", "", "HEADER"),
        ("🔮 DEFI INFINITO (Lila / Morado)", "Semáforo DeFi", "Confluencia de los 5 Pilares con Score >= 88, APY >= 45% y TVL >= $500K en activos verificados.", "Máxima prioridad de rendimiento acelerado con Real Yield dominante en Orca o Aerodrome.", "ROW"),
        ("💎 DEFI EXPONENCIAL (Cian / Azul)", "Semáforo DeFi", "Confluencia de los 5 Pilares con Score >= 80, APY entre 18% y 45% y TVL >= $300K.", "Rendimiento institucional óptimo, consistente y de bajo riesgo en Solana, Base y Arbitrum.", "ROW"),
        ("🟢 DEPOSITAR (Verde)", "Semáforo DeFi", "Score >= 70 en activos verificados. Condiciones ideales para aportar liquidez.", "Entrada táctica recomendada conectando Phantom (Solana) o Rabby (Base/EVM).", "ROW"),
        ("🟡 OBSERVAR (Ámbar)", "Semáforo DeFi", "Score 55-69. Rendimiento moderado o par en fase de consolidación.", "Mantener en seguimiento antes de asignar nuevo capital.", "ROW"),
        ("🔴 ALTO RIESGO IL / VOLATILIDAD NO ACOTADA (Rojo)", "Semáforo DeFi", "Activos de volatilidad extrema no respaldada, microcaps o pools con TVL insuficiente.", "NO RECOMENDADO: El riesgo de divergencia de precio e Impermanent Loss supera a las comisiones recaudadas.", "ROW")
    ]

    r_idx = 5
    for item in items_leyenda:
        tipo = item[4]
        ws0.row_dimensions[r_idx].height = 24 if tipo == "HEADER" else 22
        
        if tipo == "HEADER":
            ws0.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=4)
            c = ws0.cell(row=r_idx, column=1, value=item[0])
            c.font = font_sec_hdr
            c.fill = fill_section
            c.alignment = Alignment(horizontal="left", vertical="center")
            for c_col in range(1, 5):
                ws0.cell(row=r_idx, column=c_col).fill = fill_section
                ws0.cell(row=r_idx, column=c_col).border = thin_border
        else:
            bg_f = fill_zebra_1 if r_idx % 2 == 1 else fill_zebra_2
            for c_col, val in enumerate(item[:4], 1):
                cell_d = ws0.cell(row=r_idx, column=c_col, value=val)
                cell_d.font = font_leyenda_bold if c_col == 1 else font_leyenda_data
                cell_d.fill = bg_f
                cell_d.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                cell_d.border = thin_border
        r_idx += 1

    # Preparar mapas de índices para navegación interna (Solo activos verificados que superan los 5 Pilares)
    solana_pools = [p for p in pools_procesados if p['red'].lower() == 'solana' and p['tvl'] >= 100_000 and p.get('es_verificado', False)]
    solana_pools.sort(key=lambda x: (x['prioridad_semaforo'], x['apy']), reverse=True)
    solana_map_fila = {p['pool_id']: (5 + i) for i, p in enumerate(solana_pools[:30])}

    evm_chains = ['base', 'arbitrum', 'ethereum', 'bsc', 'polygon', 'avalanche']
    evm_pools = [p for p in pools_procesados if p['red'].lower() in evm_chains and p['tvl'] >= 100_000 and p.get('es_verificado', False)]
    evm_pools.sort(key=lambda x: (x['prioridad_semaforo'], x['apy']), reverse=True)
    evm_map_fila = {p['pool_id']: (5 + i) for i, p in enumerate(evm_pools[:30])}

    # -------------------------------------------------------------
    # HOJA 1: TOP 30 DEFI GENERAL (CON PRECIO USD, DIAGNÓSTICO Y NAVEGACIÓN)
    # -------------------------------------------------------------
    top_general = [p for p in pools_procesados if p['tvl'] >= 100_000 and p.get('es_verificado', False)]
    top_general.sort(key=lambda x: (x['prioridad_semaforo'], x['apy']), reverse=True)

    ws1 = wb.create_sheet(title="🌟 Top 30 DeFi General")
    ws1.views.sheetView[0].showGridLines = True

    ws1.merge_cells("A1:N1")
    b1_cell = ws1["A1"]
    b1_cell.value = "🌟 TOP 30 MEJORES POOLS DE LIQUIDEZ Y RENDIMIENTO GLOBAL"
    b1_cell.font = font_title
    b1_cell.fill = fill_navy
    b1_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[1].height = 32

    ws1.merge_cells("A2:N2")
    s1_cell = ws1["A2"]
    s1_cell.value = f"Rankeado por los 5 Pilares Maestros de DeFi, Respaldo de Liquidez y APY Total | Actualizado: {obtener_fecha_hora_peru_str()} (GMT-5)"
    s1_cell.font = Font(name="Segoe UI", size=9, bold=True, italic=True, color="334155")
    s1_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[2].height = 20

    top_headers = [
        ("#", 5),
        ("Par / Token", 18),
        ("Red", 12),
        ("Protocolo DEX", 22),
        ("Billetera", 14),
        ("Acción / Semáforo", 24),
        ("Diagnóstico Cuantitativo", 28),
        ("Precio Activo ($)", 16),
        ("APY Total (Anual %)", 18),
        ("Base APY (Comisiones %)", 20),
        ("TVL ($ Liquidez)", 18),
        ("Volumen 24h ($)", 18),
        ("Score (0-100)", 14),
        ("Navegar en Excel", 22)
    ]
    ws1.row_dimensions[4].height = 26
    for col_i, (h_name, col_w) in enumerate(top_headers, 1):
        cell_h = ws1.cell(row=4, column=col_i)
        cell_h.value = h_name
        cell_h.font = font_tbl_hdr
        cell_h.fill = fill_slate
        cell_h.alignment = Alignment(horizontal="center", vertical="center")
        cell_h.border = thin_border
        col_letter = get_column_letter(col_i)
        ws1.column_dimensions[col_letter].width = col_w

    row_cur = 5
    for idx_p, p in enumerate(top_general[:30], 1):
        ws1.row_dimensions[row_cur].height = 21
        bg_row = fill_zebra_1 if idx_p % 2 == 1 else fill_zebra_2
        
        score = p.get('score', 50)
        tag = p.get('color_tag', 'GREEN')
        accion = p.get('accion', '🟢 DEPOSITAR')
        diagnostico = p.get('diagnostico', '')
        vol_24h = p.get('vol_24h', 0.0)
        tvl_val = p.get('tvl', 0.0)
        precio_val = p.get('precio_token', None)
        red_str = p.get('red', '')
        p_id = p.get('pool_id', '')
        
        if tag == 'PURPLE':
            font_acc, fill_acc = font_buy_purple, fill_buy_purple
        elif tag == 'CYAN':
            font_acc, fill_acc = font_buy_cyan, fill_buy_cyan
        elif tag == 'GREEN':
            font_acc, fill_acc = font_buy_green, fill_buy_green
        elif tag == 'AMBER':
            font_acc, fill_acc = font_wait_amber, fill_wait_amber
        else:
            font_acc, fill_acc = font_no_red, fill_no_red

        ws1.cell(row=row_cur, column=1, value=idx_p).alignment = Alignment(horizontal="center")
        ws1.cell(row=row_cur, column=2, value=p.get('simbolo', '')).alignment = Alignment(horizontal="center")
        ws1.cell(row=row_cur, column=3, value=red_str).alignment = Alignment(horizontal="center")
        ws1.cell(row=row_cur, column=4, value=p.get('proyecto_nombre', '')).alignment = Alignment(horizontal="left")
        ws1.cell(row=row_cur, column=5, value=p.get('billetera', '')).alignment = Alignment(horizontal="center")
        
        c_acc = ws1.cell(row=row_cur, column=6, value=accion)
        c_acc.alignment = Alignment(horizontal="center")
        c_acc.font = font_acc
        c_acc.fill = fill_acc
        
        ws1.cell(row=row_cur, column=7, value=diagnostico).alignment = Alignment(horizontal="left")
        
        # 8. Precio Activo ($ USD)
        c_pr = ws1.cell(row=row_cur, column=8)
        if precio_val is not None:
            c_pr.value = precio_val
            c_pr.number_format = "$#,##0.00" if precio_val >= 1.0 else "$0.0000"
        else:
            c_pr.value = "Consultar DEX"
        c_pr.alignment = Alignment(horizontal="right")
        c_pr.font = font_data_bold
        
        c_apy = ws1.cell(row=row_cur, column=9, value=p.get('apy', 0.0) / 100.0)
        c_apy.number_format = "0.00%"
        c_apy.alignment = Alignment(horizontal="right")
        c_apy.font = font_data_bold
        
        c_base = ws1.cell(row=row_cur, column=10, value=p.get('apy_base', 0.0) / 100.0)
        c_base.number_format = "0.00%"
        c_base.alignment = Alignment(horizontal="right")
        
        c_tvl = ws1.cell(row=row_cur, column=11, value=tvl_val)
        c_tvl.number_format = "$#,##0"
        c_tvl.alignment = Alignment(horizontal="right")
        
        c_vol = ws1.cell(row=row_cur, column=12, value=vol_24h if vol_24h > 0 else "N/D")
        if isinstance(c_vol.value, (int, float)):
            c_vol.number_format = "$#,##0"
        c_vol.alignment = Alignment(horizontal="right")
        
        c_sc = ws1.cell(row=row_cur, column=13, value=score)
        c_sc.alignment = Alignment(horizontal="center")
        c_sc.font = font_acc
        c_sc.fill = fill_acc

        # Hipervínculo interno interactivo
        c_nav = ws1.cell(row=row_cur, column=14)
        if red_str.lower() == 'solana':
            dest_fila = solana_map_fila.get(p_id, 5)
            c_nav.value = "👉 Abrir en Solana"
            c_nav.hyperlink = f"#'{TITULO_HOJA_SOLANA}'!A{dest_fila}"
        else:
            dest_fila = evm_map_fila.get(p_id, 5)
            c_nav.value = "👉 Abrir en EVM"
            c_nav.hyperlink = f"#'{TITULO_HOJA_EVM}'!A{dest_fila}"
        c_nav.font = font_nav_link
        c_nav.alignment = Alignment(horizontal="center")

        for col_k in range(1, 15):
            c_elem = ws1.cell(row=row_cur, column=col_k)
            c_elem.border = thin_border
            if col_k not in [6, 8, 9, 13, 14]:
                c_elem.font = font_data_bold if col_k in [1, 2] else font_data
            if col_k not in [6, 13]:
                c_elem.fill = bg_row

        row_cur += 1

    ws1.auto_filter.ref = f"A4:N{row_cur-1}"
    ws1.freeze_panes = "A5"

    # -------------------------------------------------------------
    # HOJA 2: SOLANA DEFI (COLUMNAS DEDICADAS: ORCA, KAMINO, RAYDIUM)
    # -------------------------------------------------------------
    ws2 = wb.create_sheet(title=TITULO_HOJA_SOLANA)
    ws2.views.sheetView[0].showGridLines = True

    ws2.merge_cells("A1:P1")
    b2_cell = ws2["A1"]
    b2_cell.value = "⚡ ECOSISTEMA SOLANA: POOLS DE ALTO RENDIMIENTO (BILLETERA: PHANTOM)"
    b2_cell.font = font_title
    b2_cell.fill = fill_navy
    b2_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws2.row_dimensions[1].height = 32

    ws2.merge_cells("A2:P2")
    s2_cell = ws2["A2"]
    s2_cell.value = f"Enlaces directos dedicados por DEX (Orca Whirlpools, Kamino Vaults, Raydium CLMM) | Actualizado: {obtener_fecha_hora_peru_str()} (GMT-5)"
    s2_cell.font = Font(name="Segoe UI", size=9, bold=True, italic=True, color="334155")
    s2_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws2.row_dimensions[2].height = 20

    sol_headers = [
        ("#", 5),
        ("Par / Token", 18),
        ("Red", 12),
        ("DEX Fuente", 20),
        ("Billetera", 14),
        ("Acción / Semáforo", 24),
        ("Diagnóstico Cuantitativo", 28),
        ("Precio Activo ($)", 16),
        ("APY Total (Anual %)", 18),
        ("Base APY (Comisiones %)", 20),
        ("TVL ($ Liquidez)", 18),
        ("Volumen 24h ($)", 18),
        ("Score (0-100)", 14),
        ("Enlace Orca", 20),
        ("Enlace Kamino", 20),
        ("Enlace Raydium", 20)
    ]
    ws2.row_dimensions[4].height = 26
    for col_i, (h_name, col_w) in enumerate(sol_headers, 1):
        cell_h = ws2.cell(row=4, column=col_i)
        cell_h.value = h_name
        cell_h.font = font_tbl_hdr
        cell_h.fill = fill_slate
        cell_h.alignment = Alignment(horizontal="center", vertical="center")
        cell_h.border = thin_border
        col_letter = get_column_letter(col_i)
        ws2.column_dimensions[col_letter].width = col_w

    row_cur = 5
    for idx_p, p in enumerate(solana_pools[:30], 1):
        ws2.row_dimensions[row_cur].height = 21
        bg_row = fill_zebra_1 if idx_p % 2 == 1 else fill_zebra_2
        
        score = p.get('score', 50)
        tag = p.get('color_tag', 'GREEN')
        accion = p.get('accion', '🟢 DEPOSITAR')
        diagnostico = p.get('diagnostico', '')
        vol_24h = p.get('vol_24h', 0.0)
        tvl_val = p.get('tvl', 0.0)
        precio_val = p.get('precio_token', None)
        dex_f = str(p.get('proyecto_key', '')).lower()
        
        if tag == 'PURPLE':
            font_acc, fill_acc = font_buy_purple, fill_buy_purple
        elif tag == 'CYAN':
            font_acc, fill_acc = font_buy_cyan, fill_buy_cyan
        elif tag == 'GREEN':
            font_acc, fill_acc = font_buy_green, fill_buy_green
        elif tag == 'AMBER':
            font_acc, fill_acc = font_wait_amber, fill_wait_amber
        else:
            font_acc, fill_acc = font_no_red, fill_no_red

        ws2.cell(row=row_cur, column=1, value=idx_p).alignment = Alignment(horizontal="center")
        ws2.cell(row=row_cur, column=2, value=p.get('simbolo', '')).alignment = Alignment(horizontal="center")
        ws2.cell(row=row_cur, column=3, value=p.get('red', '')).alignment = Alignment(horizontal="center")
        ws2.cell(row=row_cur, column=4, value=p.get('proyecto_nombre', '')).alignment = Alignment(horizontal="left")
        ws2.cell(row=row_cur, column=5, value=p.get('billetera', '')).alignment = Alignment(horizontal="center")
        
        c_acc = ws2.cell(row=row_cur, column=6, value=accion)
        c_acc.alignment = Alignment(horizontal="center")
        c_acc.font = font_acc
        c_acc.fill = fill_acc
        
        ws2.cell(row=row_cur, column=7, value=diagnostico).alignment = Alignment(horizontal="left")
        
        # 8. Precio Activo ($ USD)
        c_pr = ws2.cell(row=row_cur, column=8)
        if precio_val is not None:
            c_pr.value = precio_val
            c_pr.number_format = "$#,##0.00" if precio_val >= 1.0 else "$0.0000"
        else:
            c_pr.value = "Consultar DEX"
        c_pr.alignment = Alignment(horizontal="right")
        c_pr.font = font_data_bold
        
        c_apy = ws2.cell(row=row_cur, column=9, value=p.get('apy', 0.0) / 100.0)
        c_apy.number_format = "0.00%"
        c_apy.alignment = Alignment(horizontal="right")
        c_apy.font = font_data_bold
        
        c_base = ws2.cell(row=row_cur, column=10, value=p.get('apy_base', 0.0) / 100.0)
        c_base.number_format = "0.00%"
        c_base.alignment = Alignment(horizontal="right")
        
        c_tvl = ws2.cell(row=row_cur, column=11, value=tvl_val)
        c_tvl.number_format = "$#,##0"
        c_tvl.alignment = Alignment(horizontal="right")
        
        c_vol = ws2.cell(row=row_cur, column=12, value=vol_24h if vol_24h > 0 else "N/D")
        if isinstance(c_vol.value, (int, float)):
            c_vol.number_format = "$#,##0"
        c_vol.alignment = Alignment(horizontal="right")
        
        c_sc = ws2.cell(row=row_cur, column=13, value=score)
        c_sc.alignment = Alignment(horizontal="center")
        c_sc.font = font_acc
        c_sc.fill = fill_acc

        # 14. Enlace Orca
        c_orca = ws2.cell(row=row_cur, column=14)
        if "orca" in dex_f:
            c_orca.value = "🔗 Orca Whirlpool"
            c_orca.hyperlink = p.get('url_protocolo', "https://www.orca.so/pools")
            c_orca.font = font_link
        else:
            c_orca.value = "🔗 Buscar en Orca"
            c_orca.hyperlink = "https://www.orca.so/pools"
            c_orca.font = Font(name="Segoe UI", size=8.5, color="475569", underline="single")
        c_orca.alignment = Alignment(horizontal="center")

        # 15. Enlace Kamino
        c_kam = ws2.cell(row=row_cur, column=15)
        if "kamino" in dex_f:
            c_kam.value = "🔗 Kamino Vault"
            c_kam.hyperlink = p.get('url_protocolo', "https://app.kamino.finance")
            c_kam.font = font_link
        else:
            c_kam.value = "🔗 Buscar en Kamino"
            c_kam.hyperlink = "https://app.kamino.finance"
            c_kam.font = Font(name="Segoe UI", size=8.5, color="475569", underline="single")
        c_kam.alignment = Alignment(horizontal="center")

        # 16. Enlace Raydium
        c_ray = ws2.cell(row=row_cur, column=16)
        if "raydium" in dex_f:
            c_ray.value = "🔗 Raydium CLMM"
            c_ray.hyperlink = p.get('url_protocolo', "https://raydium.io/clmm/pools/")
            c_ray.font = font_link
        else:
            c_ray.value = "🔗 Buscar en Raydium"
            c_ray.hyperlink = "https://raydium.io/liquidity/pools/"
            c_ray.font = Font(name="Segoe UI", size=8.5, color="475569", underline="single")
        c_ray.alignment = Alignment(horizontal="center")

        for col_k in range(1, 17):
            c_elem = ws2.cell(row=row_cur, column=col_k)
            c_elem.border = thin_border
            if col_k not in [6, 8, 9, 13, 14, 15, 16]:
                c_elem.font = font_data_bold if col_k in [1, 2] else font_data
            if col_k not in [6, 13]:
                c_elem.fill = bg_row

        row_cur += 1

    ws2.auto_filter.ref = f"A4:P{row_cur-1}"
    ws2.freeze_panes = "A5"

    # -------------------------------------------------------------
    # HOJA 3: EVM DEFI (COLUMNAS DEDICADAS: AERODROME, UNISWAP, CAMELOT)
    # -------------------------------------------------------------
    ws3 = wb.create_sheet(title=TITULO_HOJA_EVM)
    ws3.views.sheetView[0].showGridLines = True

    ws3.merge_cells("A1:P1")
    b3_cell = ws3["A1"]
    b3_cell.value = "💎 ECOSISTEMA EVM: BASE, ARBITRUM Y ETHEREUM (BILLETERA: RABBY WALLET)"
    b3_cell.font = font_title
    b3_cell.fill = fill_navy
    b3_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws3.row_dimensions[1].height = 32

    ws3.merge_cells("A2:P2")
    s3_cell = ws3["A2"]
    s3_cell.value = f"Enlaces directos dedicados por DEX (Aerodrome Slipstream, Uniswap V3, Camelot DEX) | Actualizado: {obtener_fecha_hora_peru_str()} (GMT-5)"
    s3_cell.font = Font(name="Segoe UI", size=9, bold=True, italic=True, color="334155")
    s3_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws3.row_dimensions[2].height = 20

    evm_headers = [
        ("#", 5),
        ("Par / Token", 18),
        ("Red", 12),
        ("DEX Fuente", 20),
        ("Billetera", 14),
        ("Acción / Semáforo", 24),
        ("Diagnóstico Cuantitativo", 28),
        ("Precio Activo ($)", 16),
        ("APY Total (Anual %)", 18),
        ("Base APY (Comisiones %)", 20),
        ("TVL ($ Liquidez)", 18),
        ("Volumen 24h ($)", 18),
        ("Score (0-100)", 14),
        ("Enlace Aerodrome", 22),
        ("Enlace Uniswap", 22),
        ("Enlace Camelot", 22)
    ]
    ws3.row_dimensions[4].height = 26
    for col_i, (h_name, col_w) in enumerate(evm_headers, 1):
        cell_h = ws3.cell(row=4, column=col_i)
        cell_h.value = h_name
        cell_h.font = font_tbl_hdr
        cell_h.fill = fill_slate
        cell_h.alignment = Alignment(horizontal="center", vertical="center")
        cell_h.border = thin_border
        col_letter = get_column_letter(col_i)
        ws3.column_dimensions[col_letter].width = col_w

    row_cur = 5
    for idx_p, p in enumerate(evm_pools[:30], 1):
        ws3.row_dimensions[row_cur].height = 21
        bg_row = fill_zebra_1 if idx_p % 2 == 1 else fill_zebra_2
        
        score = p.get('score', 50)
        tag = p.get('color_tag', 'GREEN')
        accion = p.get('accion', '🟢 DEPOSITAR')
        diagnostico = p.get('diagnostico', '')
        vol_24h = p.get('vol_24h', 0.0)
        tvl_val = p.get('tvl', 0.0)
        precio_val = p.get('precio_token', None)
        dex_f = str(p.get('proyecto_key', '')).lower()
        
        if tag == 'PURPLE':
            font_acc, fill_acc = font_buy_purple, fill_buy_purple
        elif tag == 'CYAN':
            font_acc, fill_acc = font_buy_cyan, fill_buy_cyan
        elif tag == 'GREEN':
            font_acc, fill_acc = font_buy_green, fill_buy_green
        elif tag == 'AMBER':
            font_acc, fill_acc = font_wait_amber, fill_wait_amber
        else:
            font_acc, fill_acc = font_no_red, fill_no_red

        ws3.cell(row=row_cur, column=1, value=idx_p).alignment = Alignment(horizontal="center")
        ws3.cell(row=row_cur, column=2, value=p.get('simbolo', '')).alignment = Alignment(horizontal="center")
        ws3.cell(row=row_cur, column=3, value=p.get('red', '')).alignment = Alignment(horizontal="center")
        ws3.cell(row=row_cur, column=4, value=p.get('proyecto_nombre', '')).alignment = Alignment(horizontal="left")
        ws3.cell(row=row_cur, column=5, value=p.get('billetera', '')).alignment = Alignment(horizontal="center")
        
        c_acc = ws3.cell(row=row_cur, column=6, value=accion)
        c_acc.alignment = Alignment(horizontal="center")
        c_acc.font = font_acc
        c_acc.fill = fill_acc
        
        ws3.cell(row=row_cur, column=7, value=diagnostico).alignment = Alignment(horizontal="left")
        
        # 8. Precio Activo ($ USD)
        c_pr = ws3.cell(row=row_cur, column=8)
        if precio_val is not None:
            c_pr.value = precio_val
            c_pr.number_format = "$#,##0.00" if precio_val >= 1.0 else "$0.0000"
        else:
            c_pr.value = "Consultar DEX"
        c_pr.alignment = Alignment(horizontal="right")
        c_pr.font = font_data_bold
        
        c_apy = ws3.cell(row=row_cur, column=9, value=p.get('apy', 0.0) / 100.0)
        c_apy.number_format = "0.00%"
        c_apy.alignment = Alignment(horizontal="right")
        c_apy.font = font_data_bold
        
        c_base = ws3.cell(row=row_cur, column=10, value=p.get('apy_base', 0.0) / 100.0)
        c_base.number_format = "0.00%"
        c_base.alignment = Alignment(horizontal="right")
        
        c_tvl = ws3.cell(row=row_cur, column=11, value=tvl_val)
        c_tvl.number_format = "$#,##0"
        c_tvl.alignment = Alignment(horizontal="right")
        
        c_vol = ws3.cell(row=row_cur, column=12, value=vol_24h if vol_24h > 0 else "N/D")
        if isinstance(c_vol.value, (int, float)):
            c_vol.number_format = "$#,##0"
        c_vol.alignment = Alignment(horizontal="right")
        
        c_sc = ws3.cell(row=row_cur, column=13, value=score)
        c_sc.alignment = Alignment(horizontal="center")
        c_sc.font = font_acc
        c_sc.fill = fill_acc

        # 14. Enlace Aerodrome
        c_aero = ws3.cell(row=row_cur, column=14)
        if "aerodrome" in dex_f:
            c_aero.value = "🔗 Aerodrome Slipstream"
            c_aero.hyperlink = p.get('url_protocolo', "https://aerodrome.finance/liquidity")
            c_aero.font = font_link
        else:
            c_aero.value = "🔗 Buscar en Aerodrome"
            c_aero.hyperlink = "https://aerodrome.finance/liquidity"
            c_aero.font = Font(name="Segoe UI", size=8.5, color="475569", underline="single")
        c_aero.alignment = Alignment(horizontal="center")

        # 15. Enlace Uniswap
        c_uni = ws3.cell(row=row_cur, column=15)
        if "uniswap" in dex_f:
            c_uni.value = "🔗 Uniswap V3"
            c_uni.hyperlink = p.get('url_protocolo', "https://app.uniswap.org/explore/pools")
            c_uni.font = font_link
        else:
            c_uni.value = "🔗 Buscar en Uniswap"
            c_uni.hyperlink = "https://app.uniswap.org/explore/pools"
            c_uni.font = Font(name="Segoe UI", size=8.5, color="475569", underline="single")
        c_uni.alignment = Alignment(horizontal="center")

        # 16. Enlace Camelot
        c_cam = ws3.cell(row=row_cur, column=16)
        if "camelot" in dex_f:
            c_cam.value = "🔗 Camelot DEX"
            c_cam.hyperlink = p.get('url_protocolo', "https://app.camelot.exchange/pools")
            c_cam.font = font_link
        else:
            c_cam.value = "🔗 Buscar en Camelot"
            c_cam.hyperlink = "https://app.camelot.exchange/pools"
            c_cam.font = Font(name="Segoe UI", size=8.5, color="475569", underline="single")
        c_cam.alignment = Alignment(horizontal="center")

        for col_k in range(1, 17):
            c_elem = ws3.cell(row=row_cur, column=col_k)
            c_elem.border = thin_border
            if col_k not in [6, 8, 9, 13, 14, 15, 16]:
                c_elem.font = font_data_bold if col_k in [1, 2] else font_data
            if col_k not in [6, 13]:
                c_elem.fill = bg_row

        row_cur += 1

    ws3.auto_filter.ref = f"A4:P{row_cur-1}"
    ws3.freeze_panes = "A5"

    nombre_archivo = "Defi_Reporte_Gerencial_Directorio.xlsx"
    return guardar_reporte_excel_seguro(wb, nombre_archivo)

# ======================================================================================
# PUNTO DE ENTRADA Y MONITOREO PRINCIPAL
# ======================================================================================

def ejecutar_monitoreo_defi(notificar_telegram=None, notificar_whatsapp=None):
    """
    Ejecuta el ciclo de extracción DeFi, genera el reporte Excel y envía alertas vía Telegram si corresponde.
    """
    if notificar_whatsapp is not None and notificar_telegram is None:
        notificar_telegram = notificar_whatsapp

    if notificar_telegram is None:
        es_github_actions = os.environ.get("GITHUB_ACTIONS") == "true"
        notificar_telegram = es_github_actions

    print("="*85)
    print(" 🚀 INICIANDO MONITOR DE RENDIMIENTOS Y POOLS DEFI (LOS 5 PILARES MAESTROS)")
    print("="*85)

    if not notificar_telegram:
        print(" ℹ️  [MODO CONSULTA LOCAL]: Notificaciones Telegram DESACTIVADAS.")
        print(" 📊 [MODO CONSULTA LOCAL]: Generación de Excel Gerencial en Escritorio ACTIVA.\n")
    else:
        print(" 🚀 [MODO NUBE / ALERTAS ACTIVAS]: Notificaciones de Telegram ACTIVADAS vía Telegram Bot API.\n")

    # 1. Obtener datos de DeFiLlama
    pools_raw = obtener_datos_defillama_yields()
    if not pools_raw:
        print("[ERROR] No se obtuvieron datos de pools. Abortando.")
        return

    # 2. Procesar con los 5 Pilares Maestros y valorización de precios
    pools_procesados = procesar_pools_defi(pools_raw)
    print(f" 🔍 Pools filtrados con liquidez institucional (TVL >= $50K): {len(pools_procesados):,} oportunidades.")

    # 3. Generar Reporte Excel Gerencial en Escritorio
    ruta_excel = exportar_reporte_excel_defi(pools_procesados)

    # 4. Enviar Alerta de Telegram con Persistencia Anti-Spam
    if notificar_telegram:
        estado = cargar_estado()
        
        sol_top = [p for p in pools_procesados if p['red'].lower() == 'solana' and p['tvl'] >= 250_000 and p['score'] >= 75]
        sol_top.sort(key=lambda x: (x['prioridad_semaforo'], x['score'], x['apy']), reverse=True)
        sol_candidatos = sol_top[:3]
        
        base_top = [p for p in pools_procesados if p['red'].lower() in ['base', 'arbitrum'] and p['tvl'] >= 250_000 and p['score'] >= 75]
        base_top.sort(key=lambda x: (x['prioridad_semaforo'], x['score'], x['apy']), reverse=True)
        base_candidatos = base_top[:3]

        # Firma de los pools actuales
        firma_actual = {}
        for p in (sol_candidatos + base_candidatos):
            p_id = p.get('pool_id') or f"{p['red']}:{p['simbolo']}"
            tier = "INFINITO" if p.get('es_infinito') else ("EXPONENCIAL" if p.get('es_exponencial') else "REGULAR")
            nivel = 3 if tier == "INFINITO" else (2 if tier == "EXPONENCIAL" else 1)
            firma_actual[p_id] = {
                "simbolo": p['simbolo'],
                "red": p['red'],
                "dex": p['proyecto_nombre'],
                "accion": p['accion'],
                "tier": tier,
                "nivel": nivel,
                "apy": round(p['apy'], 1),
                "tvl": round(p['tvl'], 0)
            }

        # Evaluar condiciones de envío anti-spam
        forzar_envio = os.environ.get("FORZAR_ALERTA_DEFI", "").lower() in ["true", "1", "yes"]
        
        ultima_alerta_str = estado.get("ultima_alerta_enviada")
        firma_previa = estado.get("pools_alertados", {})
        
        minutos_transcurridos = 999999
        if ultima_alerta_str:
            try:
                try:
                    dt_ult = datetime.strptime(ultima_alerta_str, "%d/%m/%Y %H:%M:%S")
                except ValueError:
                    dt_ult = datetime.strptime(ultima_alerta_str, "%Y-%m-%d %H:%M:%S")
                tz_peru = timezone(timedelta(hours=-5))
                ahora_peru = datetime.now(tz_peru).replace(tzinfo=None)
                minutos_transcurridos = (ahora_peru - dt_ult).total_seconds() / 60.0
            except Exception:
                minutos_transcurridos = 999999

        hay_cambios = False
        detalles_cambio = []
        
        # 1. Comprobar si hay pools nuevos en el top
        pools_nuevos = set(firma_actual.keys()) - set(firma_previa.keys())
        if pools_nuevos:
            hay_cambios = True
            detalles_cambio.append(f"Nuevos pools en el radar ({len(pools_nuevos)})")
            
        # 2. Comprobar si hay UPGRADE de categoría (ej: regular -> exponencial/infinito),
        #    cambio de acción (estrategia) o variación drástica de APY (>= 25 puntos)
        for pid, info in firma_actual.items():
            if pid in firma_previa:
                prev = firma_previa[pid]
                prev_nivel = prev.get("nivel", 1)
                curr_nivel = info.get("nivel", 1)
                if curr_nivel != prev_nivel:
                    hay_cambios = True
                    tipo_var = "Subida" if curr_nivel > prev_nivel else "Bajada de tendencia"
                    detalles_cambio.append(f"Cambio ({tipo_var}) en {info['simbolo']}: {prev.get('tier','REGULAR')} -> {info['tier']}")
                elif prev.get("accion") != info["accion"]:
                    hay_cambios = True
                    detalles_cambio.append(f"Cambio de estrategia en {info['simbolo']}: {prev.get('accion')} -> {info['accion']}")
                elif abs(info["apy"] - prev.get("apy", 0)) >= 25.0:
                    hay_cambios = True
                    detalles_cambio.append(f"Variación de APY en {info['simbolo']}: {prev.get('apy')}% -> {info['apy']}%")

        debe_enviar = False
        motivo_envio = ""
        if forzar_envio:
            debe_enviar = True
            motivo_envio = "Forzado manual explícito vía FORZAR_ALERTA_DEFI=true"
        elif not ultima_alerta_str or not firma_previa:
            debe_enviar = True
            motivo_envio = "Primer ciclo de escaneo DeFi"
        elif hay_cambios:
            debe_enviar = True
            motivo_envio = f"Cambios estructurales detectados: {', '.join(detalles_cambio)}"
        elif minutos_transcurridos >= 1440: # 24 horas (Refresco diario)
            debe_enviar = True
            motivo_envio = f"Refresco diario de radar DeFi ({int(minutos_transcurridos/60)}h transcurridas)"

        if debe_enviar:
            fecha_hora_alerta = obtener_fecha_hora_peru_str()
            msg_lines = [
                "⚡ *RADAR DEFI INSTITUCIONAL: TOP YIELDS 5 PILARES* ⚡",
                f"📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)",
                "",
                "━━━━━━━━━━━━━━━━━━━━━",
                "🟣 *SOLANA (Billetera: Phantom)*",
                ""
            ]
            
            for p in sol_candidatos:
                tag_icon = "🔮" if p['es_infinito'] else ("💎" if p['es_exponencial'] else "🟢")
                pr_txt = f" (${p['precio_token']:,.2f})" if p.get('precio_token') else ""
                msg_lines.append(f"{tag_icon} *{p['simbolo']}*{pr_txt} • {p['proyecto_nombre']}")
                msg_lines.append(f"• 📈 *APY Total:* *{p['apy']:.1f}%* (Comisiones Base: {p['apy_base']:.1f}%)")
                msg_lines.append(f"• 💎 *Score Calidad:* *{p['score']}/100* | TVL: *${p['tvl']/1000:,.0f}K*")
                msg_lines.append(f"• 🛡️ *Riesgo IL:* {p['tipo_riesgo']} | {p['diagnostico']}")
                msg_lines.append(f"• 🔗 *Abrir en DEX:* {p['url_protocolo']}")
                msg_lines.append("")
                
            msg_lines.append("━━━━━━━━━━━━━━━━━━━━━")
            msg_lines.append("🔵 *BASE / ARBITRUM (Billetera: Rabby)*")
            msg_lines.append("")
            for p in base_candidatos:
                tag_icon = "🔮" if p['es_infinito'] else ("💎" if p['es_exponencial'] else "🟢")
                pr_txt = f" (${p['precio_token']:,.2f})" if p.get('precio_token') else ""
                msg_lines.append(f"{tag_icon} *{p['simbolo']}*{pr_txt} • {p['proyecto_nombre']} ({p['red']})")
                msg_lines.append(f"• 📈 *APY Total:* *{p['apy']:.1f}%* (Comisiones Base: {p['apy_base']:.1f}%)")
                msg_lines.append(f"• 💎 *Score Calidad:* *{p['score']}/100* | TVL: *${p['tvl']/1000:,.0f}K*")
                msg_lines.append(f"• 🛡️ *Riesgo IL:* {p['tipo_riesgo']} | {p['diagnostico']}")
                msg_lines.append(f"• 🔗 *Abrir en DEX:* {p['url_protocolo']}")
                msg_lines.append("")

            msg_lines.append("━━━━━━━━━━━━━━━━━━━━━")
            msg_lines.append("📊 Reporte completo en Excel: Defi_Reporte_Gerencial_Directorio.xlsx")
            
            mensaje_final = "\n".join(msg_lines)
            print(f" 📲 [RADAR DEFI]: {motivo_envio}")
            try:
                enviado = enviar_alerta_telegram(mensaje_final)
            except Exception as e_send:
                print(f" ❌ Error al enviar alerta Telegram DeFi: {e_send}")
                enviado = False
            if enviado:
                estado["ultima_alerta_enviada"] = obtener_fecha_hora_peru_str()
                estado["pools_alertados"] = firma_actual
        else:
            print(f" ℹ️  [ANTI-SPAM DEFI]: Pools estables sin cambios hace {int(minutos_transcurridos)} min. Alerta silenciada para no saturar Telegram.")

        guardar_estado(estado)
    else:
        estado = cargar_estado()
        guardar_estado(estado)

    print("\n" + "="*85)
    print(" 🌟 TOP 5 PICKS PREDICTIVOS DEFI (ALTA LIQUIDEZ Y YIELD INSTITUCIONAL)")
    print("="*85)
    top_consola = sorted(
        [p for p in pools_procesados if p.get('es_verificado') and p['tvl'] >= 250_000 and p['score'] >= 75],
        key=lambda x: (x['prioridad_semaforo'], x['score'], x['apy']),
        reverse=True
    )[:5]
    print(f" {'PAR / POOL':<18} | {'RED':<10} | {'DEX':<14} | {'APY TOTAL':<10} | {'TVL':<10} | {'SCORE':<7} | {'ACCIÓN':<18}")
    print("-" * 85)
    for p in top_consola:
        tvl_str = f"${p['tvl']/1e6:.1f}M" if p['tvl'] >= 1e6 else f"${p['tvl']/1e3:.0f}K"
        print(f" {p['simbolo']:<18} | {p['red']:<10} | {p['dex_label']:<14} | {p['apy']:>8.1f}% | {tvl_str:>10} | {p['score']:>5}/100 | {p['accion']:<18}")
    print("="*85)
    print(" ✨ RESUMEN EJECUTIVO DEFI:")
    print(f" 📊 Reporte Excel Gerencial: {ruta_excel}")
    print(" ✅ EJECUCIÓN FINALIZADA CON ÉXITO")
    print("="*85 + "\n")

def ejecutar_ciclo_alertas_defi_github():
    """Punto de entrada explícito para GitHub Actions en la nube"""
    return ejecutar_monitoreo_defi(notificar_telegram=True)

if __name__ == "__main__":
    ejecutar_monitoreo_defi(notificar_telegram=False)
