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

# Intentar importar yfinance como respaldo de mercado
try:
    import yfinance as yf
    YFINANCE_DISPONIBLE = True
except ImportError:
    YFINANCE_DISPONIBLE = False

# ======================================================================================
# CONFIGURACION DE CONTACTO Y CREDENCIALES (TELEGRAM BOT API)
# ======================================================================================
DEFAULT_TELEGRAM_BOT_TOKEN = ""
DEFAULT_TELEGRAM_CHAT_ID = ""

DIRECTORIO_BASE = os.path.dirname(os.path.abspath(__file__))
RUTA_ESTADO_LOCAL = os.path.join(DIRECTORIO_BASE, "Crypto_estado_alertas.json")
RUTA_MIS_COMPRAS = os.path.join(DIRECTORIO_BASE, "mis_compras_crypto.json")

def leer_credenciales():
    """
    Lee las credenciales del Bot de Telegram desde variables de entorno o archivo de texto local.
    """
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

def formatear_precio(precio):
    """Formatea el precio adaptándose dinámicamente a cualquier criptomoneda"""
    if precio is None:
        return "N/A"
    if precio < 0.0001:
        return f"${precio:.8f}"
    elif precio < 1.0:
        return f"${precio:.4f}"
    elif precio < 100.0:
        return f"${precio:.2f}"
    else:
        return f"${precio:,.2f}"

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
                print(f"✅ Alerta entregada exitosamente a Telegram (Chat ID: {chat_id}).")
                return True
            else:
                payload.pop("parse_mode", None)
                resp_fallback = requests.post(url, json=payload, timeout=10)
                if resp_fallback.status_code == 200 and resp_fallback.json().get("ok"):
                    print(f"✅ Alerta entregada a Telegram (Modo seguro texto plano).")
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
                print(f"✅ Alerta entregada exitosamente a Telegram (Respaldo nativo urllib).")
                return True
            else:
                # Reintento plano con urllib
                payload.pop("parse_mode", None)
                data_bytes = json.dumps(payload).encode("utf-8")
                req2 = urllib.request.Request(url, data=data_bytes, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req2, timeout=10) as resp2:
                    res_json2 = json.loads(resp2.read().decode("utf-8"))
                    if res_json2.get("ok"):
                        print(f"✅ Alerta entregada a Telegram (Respaldo plano urllib).")
                        return True
    except Exception as e:
        print(f"❌ Error de conexión con Telegram: {e}")
        return False
    return False
# Alias de compatibilidad total para no romper llamadas existentes en el bot
enviar_alerta_whatsapp = enviar_alerta_telegram

# ======================================================================================
# SISTEMA DE PERSISTENCIA Y PUNTO DE PARTIDA
# ======================================================================================

def cargar_estado():
    """Carga el estado unificado de alertas con persistencia de Punto de Partida"""
    rutas_posibles = [
        RUTA_ESTADO_LOCAL,
        os.path.join(DIRECTORIO_BASE, "Crypto_estado_alertas.json"),
        "Crypto_estado_alertas.json",
        os.path.join("Negocios Crypto", "Crypto_estado_alertas.json")
    ]
    rutas_unicas = []
    for r in rutas_posibles:
        r_abs = os.path.abspath(r)
        if r_abs not in rutas_unicas:
            rutas_unicas.append(r_abs)

    for r in rutas_unicas:
        if os.path.exists(r):
            try:
                with open(r, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        if "radar_ia" not in data:
                            data["radar_ia"] = {}
                        if "portafolio_ventas" not in data:
                            data["portafolio_ventas"] = {}
                        return data
            except Exception:
                pass
    return {"radar_ia": {}, "portafolio_ventas": {}}

def guardar_estado(estado):
    """Guarda el estado unificado en archivo JSON en todas las ubicaciones correspondientes"""
    rutas_posibles = [
        RUTA_ESTADO_LOCAL,
        os.path.join(DIRECTORIO_BASE, "Crypto_estado_alertas.json"),
        "Crypto_estado_alertas.json",
        os.path.join("Negocios Crypto", "Crypto_estado_alertas.json")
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
            print(f"[OK] Estado cripto guardado exitosamente en: {r}")
        except Exception as e:
            print(f"[AVISO] Error al guardar archivo de estado {r}: {e}")


def cargar_mis_compras():
    """Carga las compras activas de criptomonedas registradas por Carlos"""
    rutas_compras = [
        RUTA_MIS_COMPRAS,
        os.path.join(DIRECTORIO_BASE, "mis_compras.json"),
        "mis_compras_crypto.json",
        "mis_compras.json"
    ]
    for ruta in rutas_compras:
        if os.path.exists(ruta):
            try:
                with open(ruta, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"[AVISO] Error leyendo {ruta}: {e}")
    return {"compras": []}

def guardar_mis_compras(datos_compras):
    """Guarda el archivo de compras activas"""
    try:
        with open(RUTA_MIS_COMPRAS, "w", encoding="utf-8") as f:
            json.dump(datos_compras, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"[AVISO] Error guardando mis_compras_crypto.json: {e}")

# ======================================================================================
# UNIVERSO MULTISECTORIAL DE CRIPTOMONEDAS (9 SECTORES ESTRATÉGICOS WEB3 — CERO MEMECOINS)
# ======================================================================================

MEMECOINS_VETADAS = {
    'DOGE', 'SHIB', 'PEPE', 'FLOKI', 'BONK', 'WIF', 'MEME', 'BOME',
    'NEIRO', 'TURBO', 'PNUT', 'PENGU', 'TRUMP', 'MELANIA', 'BABYDOGE', '1000SATS',
    '1000CAT', '1000CHEEMS', 'PEOPLE', 'DOGS', 'HMSTR', 'CATI', 'NOT', 'MOG',
    'BRETT', 'POPCAT', 'FARTCOIN', 'ACT', 'GOAT', 'MOODENG', 'SPX', 'GIGA', 'SATS',
    'PUMP', 'MEW', 'TST', 'BROCCOLI714', 'MUBARAK', 'TUT', 'BANANAS31', '1000PEPPER',
    'WEN', 'SLERF', 'MYRO', 'DEGEN', 'COQ', 'TOSHI', 'PONKE', 'CHILLGUY'
}

STABLECOINS_Y_WRAPPED_EXCLUIDAS = {
    'USDT', 'USDC', 'FDUSD', 'TUSD', 'BUSD', 'DAI', 'USDP', 'USDE', 'EUR', 'EURI',
    'USD1', 'PYUSD', 'RLUSD', 'XUSD', 'BFUSD', 'AEUR', 'USTC', 'USDD', 'FRAX', 'GUSD',
    'PAXG', 'XAUT', 'TRY', 'BRL', 'ARS', 'GBP', 'AUD', 'JPY', 'WBTC', 'WETH',
    'WBETH', 'BNSOL', 'STETH', 'CBETH', 'USDS', 'USD0', 'U', 'KGST', 'WLFI'
}

UMBRAL_MCAP_MIN_GEMA = 30_000_000.0         # $30M USD piso anti-microcap / riesgo deslistado
UMBRAL_MCAP_MAX_GEMA = 300_000_000.0        # $300M USD techo real de asimetría (Compra Infinita)
UMBRAL_VOL_MIN_INFINITA = 5_000_000.0       # $5M USD liquidez mínima 24h en Binance Spot
UMBRAL_MIN_MCAP_FDV = 0.45                  # MIX Pilar 5: Mínimo 45% circulante vs FDV para COMPRA INFINITA
UMBRAL_RADAR_DINAMICO_TVL = 15_000_000.0    # MIX Entrega 2: TVL mínimo DeFiLlama ($15M) para candidatos dinámicos Binance Spot
UMBRAL_RADAR_DINAMICO_FEES24H = 10_000.0    # MIX Entrega 2: Ingresos/Fees reales 24h mínimos ($10K) en DeFiLlama
UMBRAL_TRACCION_ONCHAIN_TVL = 100_000_000.0 # MIX Entrega 2 (Pilar 1): TVL >= $100M otorga +2 pts de convicción on-chain
UMBRAL_TRACCION_ONCHAIN_FEES24H = 50_000.0  # MIX Entrega 2 (Pilar 1): Fees 24h >= $50K otorga +2 pts de convicción on-chain
MAX_CANDIDATOS_RADAR_DINAMICO = 12          # MIX Entrega 2: Top 12 candidatos quirúrgicos dinámicos fuera del catálogo base

FALLBACK_MCAP_FDV_RATIOS = {
    'BTC': 0.95, 'ETH': 1.00, 'BNB': 1.00, 'XRP': 0.58, 'SOL': 0.85,
    'LINK': 0.65, 'ADA': 0.80, 'XLM': 0.62, 'NEAR': 0.96, 'LTC': 0.90,
    'UNI': 0.60, 'AVAX': 0.58, 'SUI': 0.33, 'TAO': 0.42, 'ICP': 0.92,
    'AAVE': 0.94, 'ENA': 0.35, 'ONDO': 0.32, 'MKR': 0.92, 'DOT': 1.00,
    'ARB': 0.46, 'POL': 0.96, 'RENDER': 0.81, 'ATOM': 1.00, 'INJ': 0.98,
    'PYTH': 0.36, 'OM': 0.55, 'TIA': 0.52, 'FET': 0.88, 'PENDLE': 0.63,
    'LDO': 0.90, 'GRT': 0.88, 'OP': 0.40
}

FALLBACK_MARKET_CAPS_USD = {
    'BTC': 1_200_000_000_000.0, 'ETH': 205_000_000_000.0, 'BNB': 74_000_000_000.0,
    'XRP': 60_000_000_000.0,    'SOL': 43_500_000_000.0,  'LINK': 7_000_000_000.0,
    'ADA': 5_660_000_000.0,     'XLM': 4_480_000_000.0,   'NEAR': 4_300_000_000.0,
    'LTC': 3_370_000_000.0,     'UNI': 3_000_000_000.0,   'AVAX': 2_950_000_000.0,
    'SUI': 2_820_000_000.0,     'TAO': 2_180_000_000.0,   'ICP': 1_800_000_000.0,
    'AAVE': 1_520_000_000.0,    'ENA': 1_460_000_000.0,   'ONDO': 1_380_000_000.0,
    'MKR': 1_200_000_000.0,     'DOT': 1_160_000_000.0,   'ARB': 830_000_000.0,
    'POL': 805_000_000.0,       'RENDER': 725_000_000.0,  'ATOM': 656_000_000.0,
    'INJ': 625_000_000.0,       'PYTH': 393_000_000.0,    'TIA': 337_000_000.0,
    'OM': 350_000_000.0,        'FET': 286_000_000.0,     'PENDLE': 210_000_000.0,
    'LDO': 199_000_000.0,       'GRT': 180_000_000.0,     'OP': 168_000_000.0
}

UNIVERSO_CRYPTO = {
    # --- 🏛️ SECTOR 1: CAPAS 1 & RESERVA DE VALOR ---
    'BTCUSDT': {
        'nombre': 'Bitcoin',
        'simbolo': 'BTC',
        'tipo': 'Capa 1 Nativa (Moneda)',
        'sector': 'Capas 1 / Reserva de Valor Global (Oro Digital)',
        'catalizador': 'Flujo institucional continuo vía ETFs al contado y máxima seguridad de red.',
        'cmc_slug': 'bitcoin',
        'perfil_cap': 'large_cap'
    },
    'ETHUSDT': {
        'nombre': 'Ethereum',
        'simbolo': 'ETH',
        'tipo': 'Capa 1 Nativa (Moneda)',
        'sector': 'Capas 1 / Base de Smart Contracts y DeFi Global',
        'catalizador': 'La red descentralizada más líquida del mundo y epicentro de aplicaciones financieras.',
        'cmc_slug': 'ethereum',
        'perfil_cap': 'large_cap'
    },
    'SOLUSDT': {
        'nombre': 'Solana',
        'simbolo': 'SOL',
        'tipo': 'Capa 1 Nativa (Moneda)',
        'sector': 'Capas 1 / Alta Velocidad, Bajas Tarifas y DePIN',
        'catalizador': 'Liderazgo en transacciones por segundo (TPS), volumen DEX récord y masiva adopción minorista.',
        'cmc_slug': 'solana',
        'perfil_cap': 'large_cap'
    },
    'BNBUSDT': {
        'nombre': 'BNB Chain',
        'simbolo': 'BNB',
        'tipo': 'Capa 1 Nativa (Exchange Token)',
        'sector': 'Capas 1 / Ecosistema Binance y Quemas de Oferta',
        'catalizador': 'Moneda nativa del mayor exchange mundial con quemas periódicas de suministro y Launchpools continuos.',
        'cmc_slug': 'bnb',
        'perfil_cap': 'large_cap'
    },
    'ADAUSDT': {
        'nombre': 'Cardano',
        'simbolo': 'ADA',
        'tipo': 'Capa 1 Nativa (Moneda)',
        'sector': 'Capas 1 / Proof of Stake Científico',
        'catalizador': 'Arquitectura formal bajo método científico, alta descentralización y comunidad global leal.',
        'cmc_slug': 'cardano',
        'perfil_cap': 'large_cap'
    },
    'AVAXUSDT': {
        'nombre': 'Avalanche',
        'simbolo': 'AVAX',
        'tipo': 'Capa 1 Nativa (Subredes)',
        'sector': 'Capas 1 / Subredes Institucionales y Tokenización',
        'catalizador': 'Adopción institucional mediante Subnets dedicadas para finanzas corporativas y RWA.',
        'cmc_slug': 'avalanche',
        'perfil_cap': 'large_cap'
    },
    'SUIUSDT': {
        'nombre': 'Sui Network',
        'simbolo': 'SUI',
        'tipo': 'Capa 1 Nativa (Lenguaje Move)',
        'sector': 'Capas 1 / Ultra-Rendimiento y Ejecución Paralela',
        'catalizador': 'Tecnología desarrollada por ex-ingenieros de Meta (Diem) con rápido crecimiento de liquidez y TVL.',
        'cmc_slug': 'sui',
        'perfil_cap': 'large_cap'
    },
    'NEARUSDT': {
        'nombre': 'NEAR Protocol',
        'simbolo': 'NEAR',
        'tipo': 'Capa 1 Nativa (Sharding)',
        'sector': 'Capas 1 / Sharding Dinámico e Infraestructura de IA',
        'catalizador': 'Escalabilidad masiva y enfoque estratégico en herramientas de Inteligencia Artificial para usuarios.',
        'cmc_slug': 'near-protocol',
        'perfil_cap': 'large_cap'
    },

    # --- ⚡ SECTOR 2: CAPAS 2 & ESCALABILIDAD ETHEREUM ---
    'ARBUSDT': {
        'nombre': 'Arbitrum',
        'simbolo': 'ARB',
        'tipo': 'Capa 2 (Optimistic Rollup)',
        'sector': 'Capas 2 / Rollup Líder por Liquidez y DeFi',
        'catalizador': 'El ecosistema Layer 2 de mayor volumen de negociación y actividad de contratos de Ethereum.',
        'cmc_slug': 'arbitrum',
        'perfil_cap': 'large_cap'
    },
    'OPUSDT': {
        'nombre': 'Optimism',
        'simbolo': 'OP',
        'tipo': 'Capa 2 (Superchain)',
        'sector': 'Capas 2 / Red Superchain y Ecosistema OP Stack',
        'catalizador': 'Arquitectura adoptada por gigantes institucionales como Base de Coinbase, Worldcoin y Sony.',
        'cmc_slug': 'optimism-ethereum',
        'perfil_cap': 'gema_infinita'
    },
    'POLUSDT': {
        'nombre': 'Polygon',
        'simbolo': 'POL',
        'tipo': 'Capa 2 / AggLayer',
        'sector': 'Capas 2 / Capa de Agregación de Liquidez y ZK',
        'catalizador': 'Transición a AggLayer para unificar la liquidez fragmentada entre múltiples blockchains.',
        'cmc_slug': 'polygon-ecosystem-token',
        'perfil_cap': 'large_cap'
    },

    # --- 🤖 SECTOR 3: INTELIGENCIA ARTIFICIAL CRIPTO & DePIN ---
    'TAOUSDT': {
        'nombre': 'Bittensor',
        'simbolo': 'TAO',
        'tipo': 'Capa 1 Especializada (IA)',
        'sector': 'Inteligencia Artificial / Red Neuronal Descentralizada',
        'catalizador': 'Mercado de subredes incentivadas para modelos de machine learning e inteligencia artificial abierta (Suministro escaso 21M como BTC).',
        'cmc_slug': 'bittensor',
        'perfil_cap': 'large_cap'
    },
    'FETUSDT': {
        'nombre': 'Artificial Superintelligence Alliance',
        'simbolo': 'FET',
        'tipo': 'Token de IA e Infraestructura',
        'sector': 'Inteligencia Artificial / Agentes Autónomos y AGI',
        'catalizador': 'Alianza de protocolos de IA descentralizada para construir agentes autónomos y competir con Big Tech.',
        'cmc_slug': 'artificial-superintelligence-alliance',
        'perfil_cap': 'gema_infinita'
    },
    'RENDERUSDT': {
        'nombre': 'Render Network',
        'simbolo': 'RENDER',
        'tipo': 'DePIN / Cómputo Gráfico',
        'sector': 'DePIN / Red Descentralizada de Cómputo GPU para IA',
        'catalizador': 'Red de GPUs distribuidas para entrenamiento de modelos de IA y renderizado gráfico cinematográfico.',
        'cmc_slug': 'render',
        'perfil_cap': 'large_cap'
    },
    'GRTUSDT': {
        'nombre': 'The Graph',
        'simbolo': 'GRT',
        'tipo': 'Infraestructura IA / Indexación Web3',
        'sector': 'Inteligencia Artificial / Indexación de Datos On-Chain',
        'catalizador': 'Estándar de consultas de datos Web3 (el Google de la blockchain) utilizado por cientos de protocolos DeFi e IA.',
        'cmc_slug': 'the-graph',
        'perfil_cap': 'gema_infinita'
    },
    'ICPUSDT': {
        'nombre': 'Internet Computer',
        'simbolo': 'ICP',
        'tipo': 'Capa 1 Nativa (Cloud Web3)',
        'sector': 'IA Cripto / Computación en Cadena y Serveless Web3',
        'catalizador': 'Capacidad para ejecutar modelos de Inteligencia Artificial directamente en contratos inteligentes.',
        'cmc_slug': 'internet-computer',
        'perfil_cap': 'large_cap'
    },

    # --- 💎 SECTOR 4: REAL WORLD ASSETS (RWA) & TOKENIZACIÓN ---
    'ONDOUSDT': {
        'nombre': 'Ondo Finance',
        'simbolo': 'ONDO',
        'tipo': 'Token de Gobernanza (RWA)',
        'sector': 'RWA / Tokenización de Bonos del Tesoro de EE.UU.',
        'catalizador': 'Líder en deuda soberana tokenizada con alta integración institucional junto a BlackRock BUIDL.',
        'cmc_slug': 'ondo-finance',
        'perfil_cap': 'large_cap'
    },
    'OMUSDT': {
        'nombre': 'MANTRA',
        'simbolo': 'OM',
        'tipo': 'Capa 1 Especializada (RWA)',
        'sector': 'RWA / Cumplimiento Regulatorio y Activos Reales',
        'catalizador': 'Cadena de Capa 1 diseñada para tokenizar bienes raíces y deuda corporativa bajo licencias bancarias.',
        'cmc_slug': 'mantra-dao',
        'perfil_cap': 'large_cap'
    },

    # --- 🏦 SECTOR 5: FINANZAS DESCENTRALIZADAS (DeFi) & DEX / LENDING ---
    'AAVEUSDT': {
        'nombre': 'Aave',
        'simbolo': 'AAVE',
        'tipo': 'Token de Gobernanza (DeFi Lending)',
        'sector': 'DeFi / Estándar de Oro en Préstamos Descentralizados',
        'catalizador': 'Protocolo líder de liquidez colateralizada con miles de millones en TVL y alta generación de comisiones.',
        'cmc_slug': 'aave',
        'perfil_cap': 'large_cap'
    },
    'UNIUSDT': {
        'nombre': 'Uniswap',
        'simbolo': 'UNI',
        'tipo': 'Token de Gobernanza (DEX)',
        'sector': 'DeFi / Mayor Exchange Descentralizado (AMM)',
        'catalizador': 'El exchange descentralizado con mayor volumen de negociación del mundo y expansión de Uniswap v4.',
        'cmc_slug': 'uniswap',
        'perfil_cap': 'large_cap'
    },
    'MKRUSDT': {
        'nombre': 'Maker / Sky',
        'simbolo': 'MKR',
        'tipo': 'Token de Gobernanza (DeFi / Stablecoin)',
        'sector': 'DeFi / Infraestructura de Deuda Colateralizada y RWA',
        'catalizador': 'Protocolo pionero de DAI/USDS con fuertes ingresos por bonos del Tesoro y recompras en mercado.',
        'cmc_slug': 'maker',
        'perfil_cap': 'large_cap'
    },
    'INJUSDT': {
        'nombre': 'Injective',
        'simbolo': 'INJ',
        'tipo': 'Capa 1 Especializada (DeFi)',
        'sector': 'DeFi / Blockchain Financiera de Alta Velocidad',
        'catalizador': 'Infraestructura optimizada para libros de órdenes descentralizados y quemas deflacionarias semanales.',
        'cmc_slug': 'injective-protocol',
        'perfil_cap': 'large_cap'
    },
    'ENAUSDT': {
        'nombre': 'Ethena',
        'simbolo': 'ENA',
        'tipo': 'Token de Gobernanza (Dólar Sintético)',
        'sector': 'DeFi / Dólar Sintético de Alto Rendimiento (USDe)',
        'catalizador': 'Protocolo de dólar sintético respaldado por cobertura delta-neutral con altísima demanda en Web3.',
        'cmc_slug': 'ethena-ena',
        'perfil_cap': 'large_cap'
    },

    # --- 🌐 SECTOR 6: ORÁCULOS, DATOS & CONECTIVIDAD INSTITUCIONAL ---
    'LINKUSDT': {
        'nombre': 'Chainlink',
        'simbolo': 'LINK',
        'tipo': 'Token de Utilidad (Oráculos)',
        'sector': 'Infraestructura / Oráculos e Interoperabilidad Bancaria',
        'catalizador': 'Monopolio en feeds de precios de Wall Street/DeFi y adopción del estándar CCIP por la red bancaria SWIFT.',
        'cmc_slug': 'chainlink',
        'perfil_cap': 'large_cap'
    },
    'PYTHUSDT': {
        'nombre': 'Pyth Network',
        'simbolo': 'PYTH',
        'tipo': 'Token de Utilidad (Oráculos Alta Frecuencia)',
        'sector': 'Infraestructura / Oráculos de Baja Latencia Institucional',
        'catalizador': 'Oráculo de precios de primera mano alimentado directamente por mesas institucionales y exchanges globales.',
        'cmc_slug': 'pyth-network',
        'perfil_cap': 'large_cap'
    },

    # --- 💧 SECTOR 7: LIQUID STAKING & YIELD ---
    'LDOUSDT': {
        'nombre': 'Lido DAO',
        'simbolo': 'LDO',
        'tipo': 'Token de Gobernanza (Liquid Staking)',
        'sector': 'Staking Líquido / Líder de Staking en Ethereum (stETH)',
        'catalizador': 'Protocolo dominante con cerca del 30% del Ethereum en staking bajo su contrato inteligente.',
        'cmc_slug': 'lido-dao',
        'perfil_cap': 'gema_infinita'
    },
    'PENDLEUSDT': {
        'nombre': 'Pendle Finance',
        'simbolo': 'PENDLE',
        'tipo': 'Token de Gobernanza (Yield Trading)',
        'sector': 'DeFi / Negociación de Rendimientos Futuros',
        'catalizador': 'Pionero en separar el principal del interés de activos de staking, atrayendo capital institucional masivo.',
        'cmc_slug': 'pendle',
        'perfil_cap': 'gema_infinita'
    },

    # --- ⚡ SECTOR 8: PAGOS GLOBALES ---
    'XRPUSDT': {
        'nombre': 'Ripple / XRP',
        'simbolo': 'XRP',
        'tipo': 'Moneda Nativa (XRPL)',
        'sector': 'Pagos Globales / Liquidación Bancaria Transfronteriza',
        'catalizador': 'Claridad jurídica internacional, acuerdos bancarios transfronterizos y expansión de stablecoin RLUSD.',
        'cmc_slug': 'xrp',
        'perfil_cap': 'large_cap'
    },
    'XLMUSDT': {
        'nombre': 'Stellar Lumens',
        'simbolo': 'XLM',
        'tipo': 'Moneda Nativa (Pagos Globales)',
        'sector': 'Pagos Globales / Remesas e Inclusión Financiera',
        'catalizador': 'Alianzas con MoneyGram y emisores de stablecoins reguladas (USDC) para remesas instantáneas.',
        'cmc_slug': 'stellar',
        'perfil_cap': 'large_cap'
    },
    'LTCUSDT': {
        'nombre': 'Litecoin',
        'simbolo': 'LTC',
        'tipo': 'Capa 1 Nativa (Pagos P2P)',
        'sector': 'Pagos Rápidos / Plata Digital y Bajas Comisiones',
        'catalizador': 'Más de 12 años con 100% de operatividad ininterrumpida y sólida aceptación en comercios.',
        'cmc_slug': 'litecoin',
        'perfil_cap': 'large_cap'
    },

    # --- 🌉 SECTOR 9: INTEROPERABILIDAD & REDES MODULARES ---
    'DOTUSDT': {
        'nombre': 'Polkadot',
        'simbolo': 'DOT',
        'tipo': 'Capa 1 Nativa (Relay Chain)',
        'sector': 'Interoperabilidad / Red de Parachains Interconectadas',
        'catalizador': 'Seguridad compartida, modelo Polkadot 2.0 (Agile Coretime) y puentes sin intermediarios.',
        'cmc_slug': 'polkadot-new',
        'perfil_cap': 'large_cap'
    },
    'ATOMUSDT': {
        'nombre': 'Cosmos Hub',
        'simbolo': 'ATOM',
        'tipo': 'Capa 1 Nativa (Cosmos Hub)',
        'sector': 'Interoperabilidad / Internet de las Blockchains (IBC)',
        'catalizador': 'Estándar del protocolo IBC que conecta decenas de redes independientes (Injective, Celestia, Osmosis).',
        'cmc_slug': 'cosmos',
        'perfil_cap': 'large_cap'
    },
    'TIAUSDT': {
        'nombre': 'Celestia',
        'simbolo': 'TIA',
        'tipo': 'Capa 1 Modular (Data Availability)',
        'sector': 'Interoperabilidad / Disponibilidad de Datos Modular',
        'catalizador': 'Primera red modular de disponibilidad de datos diseñada para escalar miles de rollups Web3.',
        'cmc_slug': 'celestia',
        'perfil_cap': 'large_cap'
    }
}

# ======================================================================================
# MOTOR CUANTITATIVO Y TÉCNICO DE MERCADO
# ======================================================================================

def calcular_rsi(series_precios, periodo=14):
    """Calcula el Índice de Fuerza Relativa (RSI)"""
    if len(series_precios) < periodo + 1:
        return 50.0
    deltas = [series_precios[i] - series_precios[i-1] for i in range(1, len(series_precios))]
    ganancias = [d if d > 0 else 0.0 for d in deltas]
    perdidas = [-d if d < 0 else 0.0 for d in deltas]
    
    media_ganancia = sum(ganancias[-periodo:]) / periodo
    media_perdida = sum(perdidas[-periodo:]) / periodo
    
    if media_perdida == 0:
        return 100.0
    rs = media_ganancia / media_perdida
    return 100.0 - (100.0 / (1.0 + rs))

def calcular_medias_moviles(series_precios):
    """Calcula Media Móvil Corta (20 periodos) y Larga (50 periodos)"""
    sma_20 = sum(series_precios[-20:]) / min(len(series_precios), 20) if len(series_precios) >= 5 else series_precios[-1]
    sma_50 = sum(series_precios[-50:]) / min(len(series_precios), 50) if len(series_precios) >= 10 else series_precios[-1]
    return sma_20, sma_50

def obtener_sentimiento_mercado_fng():
    """Obtiene el Fear & Greed Index oficial del mercado cripto"""
    try:
        url = 'https://api.alternative.me/fng/?limit=1'
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=4) as r:
            data = json.loads(r.read().decode('utf-8'))
            fng = data['data'][0]
            return {
                'valor': int(fng.get('value', 50)),
                'clasificacion': fng.get('value_classification', 'Neutral')
            }
    except Exception:
        return {'valor': 50, 'clasificacion': 'Neutral'}

# Mapeo de símbolos para respaldo en Yahoo Finance
YFINANCE_MAP = {
    'SUI': 'SUI20947-USD',
    'POL': 'POL28321-USD',
    'TAO': 'TAO22974-USD',
    'UNI': 'UNI7083-USD',
}

def obtener_precio(ticket):
    """Obtiene el precio actual de un ticker mediante múltiples fuentes globales de alta disponibilidad"""
    simbolo = ticket.replace("USDT", "") if ticket.endswith("USDT") else ticket
    
    # 1. Binance Vision & Binance Global & Binance US (Sin bloqueo geográfico)
    endpoints_binance = [
        f"https://data-api.binance.vision/api/v3/ticker/price?symbol={ticket}",
        f"https://api.binance.com/api/v3/ticker/price?symbol={ticket}",
        f"https://api.binance.us/api/v3/ticker/price?symbol={ticket}"
    ]
    for url in endpoints_binance:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=4) as response:
                data = json.loads(response.read().decode('utf-8'))
                if 'price' in data:
                    return float(data['price'])
        except Exception:
            continue

    # 2. Bybit Spot API
    try:
        url_bb = f"https://api.bybit.com/v5/market/tickers?category=spot&symbol={ticket}"
        req_bb = urllib.request.Request(url_bb, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req_bb, timeout=4) as r_bb:
            d_bb = json.loads(r_bb.read().decode('utf-8'))
            list_bb = d_bb.get('result', {}).get('list', [])
            if list_bb and 'lastPrice' in list_bb[0]:
                return float(list_bb[0]['lastPrice'])
    except Exception:
        pass

    # 3. Coinbase Spot API
    if ticket.endswith("USDT"):
        try:
            url_cb = f"https://api.coinbase.com/v2/prices/{simbolo}-USD/spot"
            req_cb = urllib.request.Request(url_cb, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req_cb, timeout=4) as response:
                data = json.loads(response.read().decode('utf-8'))
                if 'data' in data and 'amount' in data['data']:
                    return float(data['data']['amount'])
        except Exception:
            pass

    # 4. KuCoin API
    try:
        url_kc = f"https://api.kucoin.com/api/v1/market/orderbook/level1?symbol={simbolo}-USDT"
        req_kc = urllib.request.Request(url_kc, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req_kc, timeout=4) as r_kc:
            d_kc = json.loads(r_kc.read().decode('utf-8'))
            if d_kc.get('code') == '200000' and 'price' in d_kc.get('data', {}):
                return float(d_kc['data']['price'])
    except Exception:
        pass

    # 5. Yahoo Finance
    if YFINANCE_DISPONIBLE:
        try:
            yf_sym = YFINANCE_MAP.get(simbolo, f"{simbolo}-USD")
            t = yf.Ticker(yf_sym)
            precio = t.fast_info['last_price']
            if precio is not None:
                return float(precio)
        except Exception:
            pass

    return None

def _consultar_klines_multifuente(ticker_key, simbolo):
    """
    Consulta velas históricas diarias OHLCV (60 periodos) usando múltiples proveedores resilientes.
    Retorna: (opens, highs, lows, precios_cierre, volumenes_quote, proveedor)
    """
    # 1. Binance Vision & Binance Global & Binance US (data-api.binance.vision es público y no bloquea IPs de EE.UU.)
    endpoints_binance = [
        f"https://data-api.binance.vision/api/v3/klines?symbol={ticker_key}&interval=1d&limit=60",
        f"https://api.binance.com/api/v3/klines?symbol={ticker_key}&interval=1d&limit=60",
        f"https://api.binance.us/api/v3/klines?symbol={ticker_key}&interval=1d&limit=60"
    ]
    for url in endpoints_binance:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=4) as response:
                klines = json.loads(response.read().decode('utf-8'))
                if klines and isinstance(klines, list) and len(klines) >= 5:
                    opens = [float(k[1]) for k in klines]
                    highs = [float(k[2]) for k in klines]
                    lows = [float(k[3]) for k in klines]
                    precios_cierre = [float(k[4]) for k in klines]
                    vols_quote = [float(k[7]) for k in klines]
                    return opens, highs, lows, precios_cierre, vols_quote, "Binance"
        except Exception:
            continue

    # 2. Bybit Spot API (Exchange #2 Global en Volumen y Liquidez)
    try:
        url_bb = f"https://api.bybit.com/v5/market/kline?category=spot&symbol={ticker_key}&interval=D&limit=60"
        req_bb = urllib.request.Request(url_bb, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req_bb, timeout=4) as r_bb:
            d_bb = json.loads(r_bb.read().decode('utf-8'))
            list_bb = d_bb.get('result', {}).get('list', [])
            if list_bb and len(list_bb) >= 5:
                list_bb_asc = list_bb[::-1] # Bybit entrega de más reciente a más antiguo
                opens = [float(k[1]) for k in list_bb_asc]
                highs = [float(k[2]) for k in list_bb_asc]
                lows = [float(k[3]) for k in list_bb_asc]
                precios_cierre = [float(k[4]) for k in list_bb_asc]
                vols_quote = [float(k[6]) for k in list_bb_asc]
                return opens, highs, lows, precios_cierre, vols_quote, "Bybit"
    except Exception:
        pass

    # 3. Coinbase Exchange API (Mayor Exchange Regulado de EE.UU. - Wall Street)
    try:
        url_cb = f"https://api.exchange.coinbase.com/products/{simbolo}-USD/candles?granularity=86400"
        req_cb = urllib.request.Request(url_cb, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req_cb, timeout=4) as r_cb:
            candles_cb = json.loads(r_cb.read().decode('utf-8'))
            if candles_cb and isinstance(candles_cb, list) and len(candles_cb) >= 5:
                # Coinbase: [time, low, high, open, close, volume] orden descendente
                candles_cb_asc = candles_cb[:60][::-1]
                opens = [float(k[3]) for k in candles_cb_asc]
                highs = [float(k[2]) for k in candles_cb_asc]
                lows = [float(k[1]) for k in candles_cb_asc]
                precios_cierre = [float(k[4]) for k in candles_cb_asc]
                vols_quote = [float(k[4] * k[5]) for k in candles_cb_asc]
                return opens, highs, lows, precios_cierre, vols_quote, "Coinbase"
    except Exception:
        pass

    # 4. Kraken API (Exchange Institucional Histórico desde 2011)
    try:
        pair_kraken = f"{simbolo}USD" if simbolo not in ['BTC', 'ETH'] else ('XBTUSD' if simbolo == 'BTC' else 'ETHUSD')
        url_kr = f"https://api.kraken.com/0/public/OHLC?pair={pair_kraken}&interval=1440"
        req_kr = urllib.request.Request(url_kr, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req_kr, timeout=4) as r_kr:
            d_kr = json.loads(r_kr.read().decode('utf-8'))
            res_dict = d_kr.get('result', {})
            ohlc_list = None
            for key_k in res_dict.keys():
                if key_k != 'last':
                    ohlc_list = res_dict[key_k]
                    break
            if ohlc_list and len(ohlc_list) >= 5:
                ohlc_recent = ohlc_list[-60:]
                opens = [float(k[1]) for k in ohlc_recent]
                highs = [float(k[2]) for k in ohlc_recent]
                lows = [float(k[3]) for k in ohlc_recent]
                precios_cierre = [float(k[4]) for k in ohlc_recent]
                vols_quote = [float(k[4]) * float(k[6]) for k in ohlc_recent]
                return opens, highs, lows, precios_cierre, vols_quote, "Kraken"
    except Exception:
        pass

    # 5. KuCoin Spot API (Exchange Top 5 Global)
    try:
        url_kc = f"https://api.kucoin.com/api/v1/market/candles?type=1day&symbol={simbolo}-USDT"
        req_kc = urllib.request.Request(url_kc, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req_kc, timeout=4) as r_kc:
            d_kc = json.loads(r_kc.read().decode('utf-8'))
            data_kc = d_kc.get('data', [])
            if data_kc and len(data_kc) >= 5:
                data_kc_asc = data_kc[::-1]
                opens = [float(k[1]) for k in data_kc_asc]
                precios_cierre = [float(k[2]) for k in data_kc_asc]
                highs = [float(k[3]) for k in data_kc_asc]
                lows = [float(k[4]) for k in data_kc_asc]
                vols_quote = [float(k[6]) for k in data_kc_asc]
                return opens, highs, lows, precios_cierre, vols_quote, "KuCoin"
    except Exception:
        pass

    # 6. Yahoo Finance (Agregador Institucional de Respaldo de Emergencia)
    if YFINANCE_DISPONIBLE:
        try:
            yf_sym = YFINANCE_MAP.get(simbolo, f"{simbolo}-USD")
            t = yf.Ticker(yf_sym)
            df = t.history(period="60d", interval="1d")
            if len(df) >= 5:
                opens = [float(x) for x in df['Open'].tolist()]
                highs = [float(x) for x in df['High'].tolist()]
                lows = [float(x) for x in df['Low'].tolist()]
                precios_cierre = [float(x) for x in df['Close'].tolist()]
                vols_quote = [float(x) for x in (df['Close'] * df['Volume']).tolist()]
                return opens, highs, lows, precios_cierre, vols_quote, "YahooFinance"
        except Exception:
            pass

    return None, None, None, None, None, None

def _consultar_ticker_24h_multifuente(ticker_key, simbolo, precio_default, cambio_default, vol_default):
    """Obtiene métricas rápidas de 24h con respaldos continuos"""
    endpoints_binance = [
        f"https://data-api.binance.vision/api/v3/ticker/24hr?symbol={ticker_key}",
        f"https://api.binance.com/api/v3/ticker/24hr?symbol={ticker_key}",
        f"https://api.binance.us/api/v3/ticker/24hr?symbol={ticker_key}"
    ]
    for url in endpoints_binance:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=3) as r:
                d = json.loads(r.read().decode('utf-8'))
                vol = float(d.get('quoteVolume', vol_default))
                chg = float(d.get('priceChangePercent', cambio_default))
                prc = float(d.get('lastPrice', precio_default))
                return prc, chg, vol
        except Exception:
            continue

    try:
        url_bb = f"https://api.bybit.com/v5/market/tickers?category=spot&symbol={ticker_key}"
        req_bb = urllib.request.Request(url_bb, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req_bb, timeout=3) as r_bb:
            d_bb = json.loads(r_bb.read().decode('utf-8'))
            list_bb = d_bb.get('result', {}).get('list', [])
            if list_bb:
                item = list_bb[0]
                prc = float(item.get('lastPrice', precio_default))
                chg = float(item.get('price24hPcnt', 0.0)) * 100.0
                vol = float(item.get('turnover24h', vol_default))
                return prc, chg, vol
    except Exception:
        pass

    return precio_default, cambio_default, vol_default

# ======================================================================================
# OBTENCIÓN DINÁMICA DE CAPITALIZACIÓN DE MERCADO (WEB3 MARKET CAP EN VIVO)
# ======================================================================================
_CACHE_MARKET_CAPS = {'timestamp': 0.0, 'data': {}, 'fdv': {}, 'names': {}}
_CACHE_DEFILLAMA = {'timestamp': 0.0, 'data': {}}

def _formatear_usd_corto(valor):
    """Formatea montos USD grandes en formato compacto ($2.38B, $45.2M, $120K)."""
    try:
        v = float(valor or 0.0)
    except (ValueError, TypeError):
        return "N/D"
    if v >= 1_000_000_000.0:
        return f"${v / 1_000_000_000.0:.2f}B"
    if v >= 1_000_000.0:
        return f"${v / 1_000_000.0:.1f}M"
    if v >= 1_000.0:
        return f"${v / 1_000.0:.1f}K"
    if v > 0.0:
        return f"${v:,.0f}"
    return "N/D"

def obtener_market_caps_dinamicos():
    """
    Obtiene capitalizaciones de mercado y FDV (Fully Diluted Valuation) en tiempo real desde CoinGecko (100% gratis).
    Consulta hasta Top 500 (page=1 y page=2 opcional) con caché en memoria de 15 minutos para cubrir tanto
    el catálogo Web3 como los candidatos quirúrgicos del Radar Dinámico de Binance Spot.
    """
    global _CACHE_MARKET_CAPS
    ahora = time.time()
    if ahora - _CACHE_MARKET_CAPS['timestamp'] < 900.0 and _CACHE_MARKET_CAPS['data']:
        return _CACHE_MARKET_CAPS['data']
        
    mcap_dict = {}
    fdv_dict = {}
    names_dict = {}
    try:
        for page_num in (1, 2):
            try:
                url = f'https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=250&page={page_num}'
                req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=6) as response:
                    items = json.loads(response.read().decode('utf-8'))
                    if not isinstance(items, list):
                        continue
                    for item in items:
                        sym = str(item.get('symbol', '')).upper().strip()
                        slug = str(item.get('id', '')).lower().strip()
                        cname = str(item.get('name', '')).strip()
                        mc = item.get('market_cap')
                        fdv = item.get('fully_diluted_valuation')
                        if (fdv is None or float(fdv or 0) <= 0) and item.get('total_supply') and item.get('current_price'):
                            try:
                                fdv = float(item['total_supply']) * float(item['current_price'])
                            except Exception:
                                fdv = None
                        if mc is not None and float(mc) > 0:
                            mc_f = float(mc)
                            if sym and sym not in mcap_dict:
                                mcap_dict[sym] = mc_f
                                if cname:
                                    names_dict[sym] = cname
                            if slug and slug not in mcap_dict:
                                mcap_dict[slug] = mc_f
                            if fdv is not None and float(fdv) >= mc_f:
                                if sym and sym not in fdv_dict:
                                    fdv_dict[sym] = float(fdv)
                                if slug and slug not in fdv_dict:
                                    fdv_dict[slug] = float(fdv)
            except Exception:
                if page_num == 1:
                    raise
                break
                    
        # Mapeos especiales
        if 'POLYGON-ECOSYSTEM-TOKEN' in mcap_dict and 'POL' not in mcap_dict:
            mcap_dict['POL'] = mcap_dict['POLYGON-ECOSYSTEM-TOKEN']
        if 'POLYGON-ECOSYSTEM-TOKEN' in fdv_dict and 'POL' not in fdv_dict:
            fdv_dict['POL'] = fdv_dict['POLYGON-ECOSYSTEM-TOKEN']
            
        if mcap_dict:
            _CACHE_MARKET_CAPS['timestamp'] = ahora
            _CACHE_MARKET_CAPS['data'] = mcap_dict
            _CACHE_MARKET_CAPS['fdv'] = fdv_dict
            _CACHE_MARKET_CAPS['names'] = names_dict
    except Exception:
        if _CACHE_MARKET_CAPS['data']:
            return _CACHE_MARKET_CAPS['data']
    return _CACHE_MARKET_CAPS['data']

def obtener_fdvs_dinamicos():
    """Retorna el mapa de FDVs cargado en caché desde la misma llamada pública a CoinGecko."""
    obtener_market_caps_dinamicos()
    return _CACHE_MARKET_CAPS.get('fdv', {})

def obtener_metricas_defillama():
    """
    MIX Entrega 2 — Consulta 100% pública y gratuita a DeFiLlama:
    - /v2/chains (TVL de redes Layer 1 / Layer 2)
    - /protocols (TVL y categoría real de protocolos Web3/DeFi)
    - /overview/fees (Ingresos / comisiones reales on-chain 24h y 30d)
    Retorna diccionario por símbolo en mayúsculas: {tvl, fees_24h, fees_30d, category, name, is_meme, is_cex}.
    """
    global _CACHE_DEFILLAMA
    ahora = time.time()
    if ahora - _CACHE_DEFILLAMA['timestamp'] < 900.0 and _CACHE_DEFILLAMA['data']:
        return _CACHE_DEFILLAMA['data']

    def _fetch_dl(url, timeout=12):
        req = urllib.request.Request(url, headers={'User-Agent': 'BOTCDA-QuantEngine/2.9'})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))

    by_sym = {}
    slug_to_sym = {}
    parent_to_sym = {}
    name_to_sym = {}

    try:
        # 1. Redes / Blockchains (TVL nativo de cadena)
        try:
            chains = _fetch_dl('https://api.llama.fi/v2/chains', timeout=10)
            if isinstance(chains, list):
                for ch in chains:
                    cname = str(ch.get('name') or '').strip()
                    gecko_id = str(ch.get('gecko_id') or '').lower().strip()
                    sym = str(ch.get('tokenSymbol') or '').upper().strip()
                    # Corrección explícita de alias históricos en DeFiLlama
                    if gecko_id == 'the-open-network' or cname.upper() == 'TON':
                        sym = 'TON'
                    elif sym == 'MATIC' and gecko_id == 'matic-network':
                        sym = 'POL'
                    tvl = float(ch.get('tvl') or 0.0)
                    if not sym or sym in ('-', 'NONE', 'NULL') or tvl <= 0.0:
                        continue
                    cur = by_sym.setdefault(sym, {
                        'tvl': 0.0, 'fees_24h': 0.0, 'fees_30d': 0.0,
                        'category': 'Layer 1 / Chain', 'name': cname or sym,
                        'is_meme': False, 'is_cex': False
                    })
                    if tvl > cur['tvl']:
                        cur['tvl'] = tvl
                        cur['name'] = cname or sym
                        cur['category'] = 'Layer 1 / Chain'
                    if cname:
                        name_to_sym[cname.lower()] = sym
                    if gecko_id:
                        slug_to_sym[gecko_id] = sym
        except Exception:
            pass

        # 2. Protocolos Web3 / DeFi (excluye balances custodiados de CEX)
        protos = _fetch_dl('https://api.llama.fi/protocols', timeout=12)
        if isinstance(protos, list):
            for p in protos:
                sym = str(p.get('symbol') or '').upper().strip()
                if not sym or sym in ('-', 'NONE', 'NULL'):
                    continue
                if sym == 'MATIC':
                    sym = 'POL'
                cat = str(p.get('category') or '').strip()
                cat_low = cat.lower()
                slug = str(p.get('slug') or '').lower().strip()
                parent = str(p.get('parentProtocol') or '').lower().strip()
                pname = str(p.get('name') or '').strip()
                tvl = max(0.0, float(p.get('tvl') or 0.0))
                is_cex = (cat_low == 'cex')
                is_meme = ('meme' in cat_low)

                if slug:
                    slug_to_sym[slug] = sym
                if parent:
                    parent_to_sym[parent] = sym
                if pname:
                    name_to_sym[pname.lower()] = sym

                cur = by_sym.setdefault(sym, {
                    'tvl': 0.0, 'fees_24h': 0.0, 'fees_30d': 0.0,
                    'category': cat or 'Web3 Protocol', 'name': pname or sym,
                    'is_meme': False, 'is_cex': False
                })
                if is_meme:
                    cur['is_meme'] = True
                if is_cex:
                    if cur['tvl'] <= 0.0:
                        cur['is_cex'] = True
                    continue  # No inflar TVL con fondos custodiados de exchanges centralizados
                # Evitar doble conteo si ya es Layer 1 o Bridge sobre cadena: conservar el máximo real
                if tvl > cur['tvl']:
                    cur['tvl'] = tvl
                    if cur['category'] != 'Layer 1 / Chain' or cat_low not in ('bridge', 'canonical bridge'):
                        cur['category'] = cat or cur['category']
                        cur['name'] = pname or cur['name']

        # 3. Ingresos / Fees reales on-chain (24h y 30d)
        try:
            fees_raw = _fetch_dl('https://api.llama.fi/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true', timeout=12)
            for fp in (fees_raw.get('protocols') or []):
                slug = str(fp.get('slug') or '').lower().strip()
                parent = str(fp.get('parentProtocol') or '').lower().strip()
                fname = str(fp.get('name') or '').lower().strip()
                sym = slug_to_sym.get(slug) or parent_to_sym.get(parent) or name_to_sym.get(fname)
                if sym and sym in by_sym:
                    by_sym[sym]['fees_24h'] += max(0.0, float(fp.get('total24h') or 0.0))
                    by_sym[sym]['fees_30d'] += max(0.0, float(fp.get('total30d') or 0.0))
        except Exception:
            pass

        # Alias SKY <-> MKR
        if 'SKY' in by_sym and 'MKR' not in by_sym:
            by_sym['MKR'] = dict(by_sym['SKY'])
        elif 'MKR' in by_sym and 'SKY' not in by_sym:
            by_sym['SKY'] = dict(by_sym['MKR'])

        if by_sym:
            _CACHE_DEFILLAMA['timestamp'] = ahora
            _CACHE_DEFILLAMA['data'] = by_sym
    except Exception as e_dl:
        print(f"    ⚠️ [AVISO DEFILLAMA]: No se pudo consultar métricas on-chain ({e_dl}); operando con catálogo Web3 base.")
        if _CACHE_DEFILLAMA['data']:
            return _CACHE_DEFILLAMA['data']

    return _CACHE_DEFILLAMA.get('data', {})

def _mapear_sector_defillama(categoria):
    """Mapea categorías oficiales de DeFiLlama hacia los sectores estratégicos Web3."""
    c = str(categoria or '').lower()
    if any(k in c for k in ['ai', 'artificial', 'depin', 'compute', 'storage', 'gpu']):
        return f"Radar Dinámico • IA & DePIN ({categoria})"
    if any(k in c for k in ['rwa', 'real world', 'treasury']):
        return f"Radar Dinámico • RWA ({categoria})"
    if any(k in c for k in ['layer 1', 'chain']):
        return f"Radar Dinámico • Capas 1 / Red ({categoria})"
    if any(k in c for k in ['lending', 'dex', 'derivatives', 'cdp', 'yield', 'liquidity', 'perp', 'synthetics']):
        return f"Radar Dinámico • DeFi Institucional ({categoria})"
    if any(k in c for k in ['staking', 'restaking', 'liquid']):
        return f"Radar Dinámico • Liquid Staking ({categoria})"
    if any(k in c for k in ['oracle', 'index', 'data']):
        return f"Radar Dinámico • Oráculos & Infraestructura ({categoria})"
    if any(k in c for k in ['bridge', 'cross chain', 'rollup', 'layer 2']):
        return f"Radar Dinámico • Capas 2 & Interoperabilidad ({categoria})"
    return f"Radar Dinámico • Web3 ({categoria or 'Protocolo'})"

def escanear_candidatos_dinamicos_binance(metricas_dl=None):
    """
    MIX Entrega 2 — Escáner Dinámico de TODO Binance Spot (*USDT) fuera del catálogo base de 33 activos.
    Cruza liquidez Spot real (>= $5M) con tracción on-chain verificada en DeFiLlama (TVL >= $15M o Fees 24h >= $10K),
    aplicando veto absoluto a memecoins, stablecoins, tokens apalancados y CEX.
    Retorna hasta MAX_CANDIDATOS_RADAR_DINAMICO candidatos quirúrgicos ordenados por tracción real.
    """
    if metricas_dl is None:
        metricas_dl = obtener_metricas_defillama()
    if not metricas_dl:
        return []

    tickers_raw = None
    for url in (
        'https://data-api.binance.vision/api/v3/ticker/24hr',
        'https://api.binance.com/api/v3/ticker/24hr',
        'https://api.binance.us/api/v3/ticker/24hr'
    ):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'BOTCDA-QuantEngine/2.9'})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                if isinstance(data, list) and len(data) >= 30:
                    tickers_raw = data
                    break
        except Exception:
            continue

    if not tickers_raw:
        return []

    obtener_market_caps_dinamicos()
    cg_names = _CACHE_MARKET_CAPS.get('names', {})
    base_symbols = {cfg['simbolo'].upper() for cfg in UNIVERSO_CRYPTO.values()}
    candidatos = []

    for item in tickers_raw:
        pair = str(item.get('symbol') or '').upper().strip()
        if not pair.endswith('USDT') or len(pair) <= 4:
            continue
        if pair in UNIVERSO_CRYPTO:
            continue
        base = pair[:-4]
        if base in base_symbols or base in STABLECOINS_Y_WRAPPED_EXCLUIDAS or base in MEMECOINS_VETADAS:
            continue
        if any(base.endswith(suf) for suf in ('UP', 'DOWN', 'BULL', 'BEAR', '3L', '3S')):
            continue
        try:
            qvol = float(item.get('quoteVolume') or 0.0)
            last_px = float(item.get('lastPrice') or 0.0)
        except (ValueError, TypeError):
            continue
        if last_px <= 0.0 or qvol < UMBRAL_VOL_MIN_INFINITA:
            continue

        dl = metricas_dl.get(base)
        if not dl or dl.get('is_meme') or dl.get('is_cex'):
            continue
        tvl = float(dl.get('tvl') or 0.0)
        fees24 = float(dl.get('fees_24h') or 0.0)
        fees30 = float(dl.get('fees_30d') or 0.0)
        if tvl < UMBRAL_RADAR_DINAMICO_TVL and fees24 < UMBRAL_RADAR_DINAMICO_FEES24H:
            continue

        cat = str(dl.get('category') or 'Web3 Protocol')
        nombre_real = cg_names.get(base) or str(dl.get('name') or base)
        traccion_score = tvl + (fees24 * 365.0)
        candidatos.append({
            'ticker': pair,
            'simbolo': base,
            'nombre': nombre_real,
            'sector': _mapear_sector_defillama(cat),
            'catalizador': (
                f"Descubierto por Radar Dinámico Binance Spot (Vol 24h {_formatear_usd_corto(qvol)}) "
                f"con tracción verificada en DeFiLlama: TVL {_formatear_usd_corto(tvl)} | "
                f"Ingresos/Fees 24h {_formatear_usd_corto(fees24)} (30d {_formatear_usd_corto(fees30)})."
            ),
            'tvl_usd': tvl,
            'fees_24h_usd': fees24,
            'fees_30d_usd': fees30,
            'defillama_cat': cat,
            'es_radar_dinamico': True,
            'traccion_score': traccion_score
        })

    candidatos.sort(key=lambda x: x['traccion_score'], reverse=True)
    return candidatos[:MAX_CANDIDATOS_RADAR_DINAMICO]

def calcular_atr_14(highs, lows, closes, periodo=14):
    """Calcula el Average True Range (ATR-14) real sobre velas diarias 1D (MIX Escudo Stop Loss)."""
    if not closes or len(closes) < 3:
        return 0.0, 0.0
    n = min(periodo, len(closes) - 1)
    trs = []
    for i in range(len(closes) - n, len(closes)):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1])
        )
        trs.append(tr)
    atr_val = sum(trs) / len(trs) if trs else 0.0
    last_c = closes[-1]
    atr_pct = (atr_val / last_c) * 100.0 if last_c > 0 and atr_val > 0 else 0.0
    return atr_val, round(atr_pct, 2)

def evaluar_regimen_btc(datos_btc):
    """Determina el Régimen de Mercado BTC en vivo (ALCISTA / NEUTRAL / DEFENSIVO) para MIX Pilar 3."""
    if not datos_btc or not datos_btc.get('exito'):
        return {'regimen': 'NEUTRAL', 'ret_7d': 0.0, 'detalle': 'BTC sin datos en vivo'}
    p = float(datos_btc.get('precio_actual', 0.0))
    s20 = float(datos_btc.get('sma_20', 0.0))
    s50 = float(datos_btc.get('sma_50', 0.0))
    r7 = float(datos_btc.get('retorno_7d', 0.0))
    c24 = float(datos_btc.get('cambio_24h', 0.0))
    if s50 > 0 and s20 > 0:
        if p < s50 * 0.96 or (p < s50 and r7 <= -6.0) or c24 <= -5.5:
            return {'regimen': 'DEFENSIVO', 'ret_7d': r7, 'detalle': f"BTC DEFENSIVO (P ${p:,.0f} < SMA50 ${s50:,.0f} | 7d {r7:+.1f}%)"}
        elif p >= s50 and p >= s20:
            return {'regimen': 'ALCISTA', 'ret_7d': r7, 'detalle': f"BTC ALCISTA (P ${p:,.0f} > SMA20/50 | 7d {r7:+.1f}%)"}
        else:
            return {'regimen': 'NEUTRAL', 'ret_7d': r7, 'detalle': f"BTC NEUTRAL (P ${p:,.0f} | SMA50 ${s50:,.0f} | 7d {r7:+.1f}%)"}
    return {'regimen': 'NEUTRAL', 'ret_7d': r7, 'detalle': f"BTC NEUTRAL (24h {c24:+.1f}%)"}

def obtener_datos_mercado_crypto(ticker_key, meta_dinamica=None, metricas_dl=None):
    """
    Obtiene datos históricos, volumen 24h, métricas técnicas y retroceso de 60 días.
    Soporta cualquier activo de UNIVERSO_CRYPTO y cualquier par USDT del Radar Dinámico Binance Spot + DeFiLlama.
    Implementa arquitectura de alta disponibilidad anti-bloqueos geográficos.
    """
    es_radar_dinamico = bool(meta_dinamica and meta_dinamica.get('es_radar_dinamico'))
    if ticker_key in UNIVERSO_CRYPTO:
        cfg = UNIVERSO_CRYPTO[ticker_key]
        simbolo = cfg['simbolo']
        nombre = cfg['nombre']
        sector = cfg['sector']
        catalizador = cfg['catalizador']
        perfil_cap = cfg.get('perfil_cap', 'large_cap')
    elif meta_dinamica:
        simbolo = str(meta_dinamica.get('simbolo') or ticker_key.replace("USDT", "")).upper()
        nombre = str(meta_dinamica.get('nombre') or simbolo)
        sector = str(meta_dinamica.get('sector') or "Radar Dinámico • Binance Spot Web3")
        catalizador = str(meta_dinamica.get('catalizador') or "Candidato quirúrgico Binance Spot + DeFiLlama.")
        perfil_cap = 'large_cap'
    else:
        simbolo = ticker_key.replace("USDT", "")
        nombre = simbolo
        sector = "Ecosistema Cripto Global / Binance Spot"
        catalizador = "Criptoactivo evaluado bajo el modelo predictivo cuantitativo de soporte y volumen."
        perfil_cap = 'large_cap'

    # Métricas on-chain DeFiLlama (TVL e Ingresos/Fees reales 24h/30d) para MIX Entrega 2
    dl_info = {}
    if isinstance(metricas_dl, dict) and simbolo in metricas_dl:
        dl_info = metricas_dl[simbolo]
    elif isinstance(_CACHE_DEFILLAMA.get('data'), dict) and simbolo in _CACHE_DEFILLAMA['data']:
        dl_info = _CACHE_DEFILLAMA['data'][simbolo]
    tvl_usd = float((meta_dinamica.get('tvl_usd') if meta_dinamica else 0.0) or dl_info.get('tvl') or 0.0)
    fees_24h_usd = float((meta_dinamica.get('fees_24h_usd') if meta_dinamica else 0.0) or dl_info.get('fees_24h') or 0.0)
    fees_30d_usd = float((meta_dinamica.get('fees_30d_usd') if meta_dinamica else 0.0) or dl_info.get('fees_30d') or 0.0)
    defillama_cat = str((meta_dinamica.get('defillama_cat') if meta_dinamica else '') or dl_info.get('category') or '')
    defillama_is_meme = bool(dl_info.get('is_meme', False))
    origen_radar = "🚀 Radar Dinámico (Binance+DeFiLlama)" if es_radar_dinamico else "Catálogo Base Web3 (33)"

    try:
        opens, highs, lows, precios_cierre, vols_quote, proveedor = _consultar_klines_multifuente(ticker_key, simbolo)
        
        if precios_cierre and len(precios_cierre) >= 5:
            precio_actual = precios_cierre[-1]
            precio_previo = precios_cierre[-2]
            cambio_24h = ((precio_actual - precio_previo) / precio_previo) * 100.0
            volumen_24h_usdt = vols_quote[-1] if vols_quote else 0.0

            precio_actual, cambio_24h, volumen_24h_usdt = _consultar_ticker_24h_multifuente(
                ticker_key, simbolo, precio_actual, cambio_24h, volumen_24h_usdt
            )
            
            max_high = max(highs)
            idx_max = highs.index(max_high)
            dias_caida = len(highs) - 1 - idx_max
            
            pct_caida = ((precio_actual - max_high) / max_high) * 100.0 if max_high > precio_actual else 0.0
            
            vols_previos = vols_quote[-11:-1] if len(vols_quote) >= 11 else vols_quote[:-1]
            vol_promedio = sum(vols_previos) / len(vols_previos) if vols_previos else volumen_24h_usdt
            ratio_volumen = (volumen_24h_usdt / vol_promedio) if vol_promedio > 0 else 1.0
            
            rsi_actual = calcular_rsi(precios_cierre, periodo=14)
            rsi_previo = calcular_rsi(precios_cierre[:-1], periodo=14) if len(precios_cierre) >= 16 else rsi_actual
            sma_20, sma_50 = calcular_medias_moviles(precios_cierre)

            # MIX Trader Pro: Retorno 7d, ATR-14 real, Confirmación de Piso / Giro y Régimen de Volumen
            retorno_7d = ((precios_cierre[-1] - precios_cierre[-8]) / precios_cierre[-8]) * 100.0 if len(precios_cierre) >= 8 and precios_cierre[-8] > 0 else 0.0
            atr_14, atr_pct = calcular_atr_14(highs, lows, precios_cierre, periodo=14)
            c_open, c_high, c_low, c_close = opens[-1], highs[-1], lows[-1], precios_cierre[-1]
            prev_low = lows[-2] if len(lows) >= 2 else c_low
            rango_vela = max(c_high - c_low, 1e-12)
            pos_cierre_vela = (c_close - c_low) / rango_vela
            piso_confirmado = bool((c_close >= c_open) or (pos_cierre_vela >= 0.45) or (c_low >= prev_low * 0.992) or (rsi_actual >= rsi_previo))
            es_cuchillo_cayendo = bool((cambio_24h <= -4.0) and (c_close < c_open) and (pos_cierre_vela < 0.30) and (c_low < prev_low * 0.99) and (rsi_actual < rsi_previo))

            if ratio_volumen >= 1.30 and cambio_24h <= -3.0 and (not piso_confirmado):
                regimen_volumen = "PÁNICO_VENTA"
            elif ratio_volumen >= 1.25 and (cambio_24h > 0.0 or (piso_confirmado and c_close >= c_open)):
                regimen_volumen = "ACUMULACIÓN"
            else:
                regimen_volumen = "NORMAL"
            
            binance_url = f"https://www.binance.com/es/trade/{simbolo}_USDT"
            tradingview_url = f"https://es.tradingview.com/symbols/{ticker_key}/"
            
            # Consulta dinámica de Market Cap y FDV en vivo para el Pilar 5 MIX
            mcaps_web3 = obtener_market_caps_dinamicos()
            fdvs_web3 = obtener_fdvs_dinamicos()
            cmc_slug = cfg.get('cmc_slug', '').lower() if ticker_key in UNIVERSO_CRYPTO else ''
            market_cap_real = mcaps_web3.get(simbolo, 0.0)
            if market_cap_real == 0.0 and simbolo == 'MKR':
                market_cap_real = mcaps_web3.get('SKY', 0.0)
            if market_cap_real == 0.0 and cmc_slug:
                market_cap_real = mcaps_web3.get(cmc_slug, 0.0)
            fuente_mcap = "CoinGecko en vivo" if market_cap_real > 0 else "Referencia conservadora"
            if market_cap_real == 0.0:
                market_cap_real = FALLBACK_MARKET_CAPS_USD.get(simbolo, 1_000_000_000.0)

            fdv_real = fdvs_web3.get(simbolo, 0.0)
            if fdv_real == 0.0 and simbolo == 'MKR':
                fdv_real = fdvs_web3.get('SKY', 0.0)
            if fdv_real == 0.0 and cmc_slug:
                fdv_real = fdvs_web3.get(cmc_slug, 0.0)
            if fdv_real >= market_cap_real and fdv_real > 0:
                mcap_fdv_ratio = max(0.01, min(1.0, market_cap_real / fdv_real))
            else:
                mcap_fdv_ratio = FALLBACK_MCAP_FDV_RATIOS.get(simbolo, 0.70)
                fdv_real = market_cap_real / mcap_fdv_ratio if mcap_fdv_ratio > 0 else market_cap_real

            return {
                'exito': True,
                'ticker': ticker_key,
                'simbolo': simbolo,
                'nombre': nombre,
                'sector': sector,
                'catalizador': catalizador,
                'perfil_cap': perfil_cap,
                'market_cap': market_cap_real,
                'fdv_usd': fdv_real,
                'mcap_fdv_ratio': round(mcap_fdv_ratio, 3),
                'fuente_mcap': fuente_mcap,
                'tvl_usd': tvl_usd,
                'fees_24h_usd': fees_24h_usd,
                'fees_30d_usd': fees_30d_usd,
                'defillama_cat': defillama_cat,
                'defillama_is_meme': defillama_is_meme,
                'es_radar_dinamico': es_radar_dinamico,
                'origen_radar': origen_radar,
                'binance_url': binance_url,
                'tradingview_url': tradingview_url,
                'precio_actual': precio_actual,
                'cambio_24h': cambio_24h,
                'precio_max': max_high,
                'dias_caida': dias_caida,
                'pct_caida': pct_caida,
                'rsi': rsi_actual,
                'rsi_previo': rsi_previo,
                'sma_20': sma_20,
                'sma_50': sma_50,
                'retorno_7d': round(retorno_7d, 2),
                'atr_14': atr_14,
                'atr_pct': atr_pct,
                'piso_confirmado': piso_confirmado,
                'es_cuchillo_cayendo': es_cuchillo_cayendo,
                'regimen_volumen': regimen_volumen,
                'volumen_24h_usdt': volumen_24h_usdt,
                'ratio_volumen': ratio_volumen,
                'proveedor': proveedor
            }
    except Exception as e:
        print(f"[ERROR] Consultando datos para {ticker_key}: {e}")
        
    return {'exito': False, 'ticker': ticker_key}

def analizar_oportunidad_crypto(datos, estado_radar=None, fng=None, ctx_btc=None):
    """
    Evalúa la confluencia estricta MIX COMPLETO: 5 Pilares Web3 + Trader Profesional (Entrega 1 + Entrega 2):
    - Pilar 1: Fundamental Web3 (9 Sectores; 0 Memecoins) + Radar Dinámico Binance Spot + Tracción On-Chain DeFiLlama (TVL & Ingresos/Fees 24h).
    - Pilar 2: Descuento Técnico RSI-14 + MIX Confirmación de Piso / Giro (bloqueo anti-cuchillo cayendo).
    - Pilar 3: Tendencia SMA20/SMA50 + MIX Filtro Régimen BTC + Fuerza Relativa ALT/BTC (7d).
    - Pilar 4: Liquidez Binance Spot (>= $5M) + MIX Volumen de Acumulación vs Pánico/Distribución.
    - Pilar 5: Market Cap Real ($30M-$300M) + MIX Ratio MCap/FDV (>= 45% anti-dilución VC).
    - Escudo Stop Loss (Semi-Auto): Volatilidad real ATR-14 (1.5x Large/Mid, 1.75x Gemas; límites 4.5%-12%).
    """
    precio = datos['precio_actual']
    rsi = datos['rsi']
    cambio_24h = datos['cambio_24h']
    sma_20 = datos['sma_20']
    sma_50 = datos['sma_50']
    ratio_vol = datos['ratio_volumen']
    pct_caida = abs(datos.get('pct_caida', 0.0))
    perfil_cap = datos.get('perfil_cap', 'large_cap')
    simbolo_chk = str(datos.get('simbolo', '')).upper().strip()
    sector_str = str(datos.get('sector', '')).lower()
    piso_confirmado = bool(datos.get('piso_confirmado', True))
    es_cuchillo_cayendo = bool(datos.get('es_cuchillo_cayendo', False))
    regimen_volumen = str(datos.get('regimen_volumen', 'NORMAL'))
    retorno_7d = float(datos.get('retorno_7d', 0.0))
    atr_pct = float(datos.get('atr_pct', 0.0))
    mcap_fdv_ratio = float(datos.get('mcap_fdv_ratio') or FALLBACK_MCAP_FDV_RATIOS.get(simbolo_chk, 0.70))
    tvl_usd = float(datos.get('tvl_usd') or 0.0)
    fees_24h_usd = float(datos.get('fees_24h_usd') or 0.0)
    fees_30d_usd = float(datos.get('fees_30d_usd') or 0.0)
    defillama_is_meme = bool(datos.get('defillama_is_meme', False))
    es_radar_dinamico = bool(datos.get('es_radar_dinamico', False))
    origen_radar = str(datos.get('origen_radar') or ("🚀 Radar Dinámico (Binance+DeFiLlama)" if es_radar_dinamico else "Catálogo Base Web3 (33)"))
    traccion_defillama_ok = (tvl_usd >= UMBRAL_TRACCION_ONCHAIN_TVL) or (fees_24h_usd >= UMBRAL_TRACCION_ONCHAIN_FEES24H)

    # Contexto Régimen BTC (MIX Pilar 3)
    if not ctx_btc:
        ctx_btc = {'regimen': 'NEUTRAL', 'ret_7d': 0.0, 'detalle': 'BTC NEUTRAL'}
    regimen_btc = str(ctx_btc.get('regimen', 'NEUTRAL')).upper()
    btc_ret_7d = float(ctx_btc.get('ret_7d', 0.0))
    es_btc = (simbolo_chk == 'BTC')
    fuerza_relativa_btc = 0.0 if es_btc else round(retorno_7d - btc_ret_7d, 2)
    liderazgo_alt_btc = (not es_btc) and (fuerza_relativa_btc >= 3.0)
    penalizacion_btc_defensivo = (not es_btc) and (regimen_btc == 'DEFENSIVO') and (not liderazgo_alt_btc)

    # --- PILAR 1: FUNDAMENTAL WEB3 + TRACCIÓN ON-CHAIN DEFILLAMA (VETO ABSOLUTO A MEMECOINS) ---
    es_memecoin = (simbolo_chk in MEMECOINS_VETADAS) or ('meme' in sector_str) or defillama_is_meme
    if es_memecoin:
        score = 0
    else:
        score = 45
        if any(k in sector_str for k in ['inteligencia artificial', 'ia cripto', 'ia & depin', 'depin', 'rwa']):
            score += 5   # Máxima convicción tecnológica e innovación Web3
        elif any(k in sector_str for k in ['capas 1', 'defi', 'oráculos', 'infraestructura']):
            score += 4   # Infraestructura base y liquidez institucional Tier-1
        elif any(k in sector_str for k in ['capas 2', 'staking', 'interoperabilidad']):
            score += 3   # Escalabilidad, Yield e Interoperabilidad Web3
        else:
            score += 2   # Pagos globales y utilidad consolidada
        if traccion_defillama_ok:
            score += 2   # MIX Entrega 2: Validación real on-chain DeFiLlama (TVL >= $100M o Fees 24h >= $50K)
    
    # --- PILAR 2: ZONA DE PRECIO Y DESCUENTO TÉCNICO (RSI-14) + MIX CONFIRMACIÓN DE PISO / GIRO ---
    if rsi < 35:
        score += 25
        estado_rsi = "Sobreventa Extrema (Fuerte descuento / Zona de Rebote)"
    elif 35 <= rsi < 48:
        score += 15
        estado_rsi = "Zona de Acumulación Barata"
    elif 48 <= rsi <= 62:
        score += 5
        estado_rsi = "Neutral / En Expansión"
    elif 62 < rsi <= 72:
        score -= 5
        estado_rsi = "Alcista Fuerte / Cerca a Resistencia"
    else:
        score -= 20
        estado_rsi = "Sobrecompra (Riesgo de corrección)"

    if es_cuchillo_cayendo:
        score -= 6
        estado_piso = "⚠️ Cuchillo cayendo (bloqueado)"
    elif piso_confirmado:
        if rsi <= 50:
            score += 2
        estado_piso = "✓ Piso confirmado"
    else:
        estado_piso = "En formación de base"
        
    # --- PILAR 3: TENDENCIA SMA20/SMA50 + MIX RÉGIMEN BTC + FUERZA RELATIVA ALT/BTC (7D) ---
    if precio > sma_20 and sma_20 > sma_50:
        score += 15
        estado_tendencia = "Estructura Alcista Sólida (Precio > SMA20 > SMA50)"
    elif precio > sma_20:
        score += 10
        estado_tendencia = "Rebote Alcista de Corto Plazo (Precio > SMA20)"
    elif precio < sma_20 and precio > sma_50:
        score += 5
        estado_tendencia = "Retroceso Saludable sobre Soporte SMA50"
    else:
        score -= 5
        estado_tendencia = "Consolidación en Base de Soporte"

    if not es_btc:
        if fuerza_relativa_btc >= 3.0:
            score += 3
        elif fuerza_relativa_btc <= -5.0:
            score -= 3
    if penalizacion_btc_defensivo:
        score -= 5
        
    # --- PILAR 4: LIQUIDEZ BINANCE SPOT + MIX VOLUMEN DE ACUMULACIÓN VS PÁNICO ---
    if regimen_volumen == "PÁNICO_VENTA":
        score -= 6
        estado_volumen = "⚠️ Volumen de Pánico / Venta (Distribución)"
    elif regimen_volumen == "ACUMULACIÓN" or (ratio_vol > 1.30 and cambio_24h > 0):
        score += 15
        estado_volumen = "✓ Acumulación Institucional (+25%/+30% comprador)"
    elif ratio_vol > 1.05:
        score += 5
        estado_volumen = "Volumen Activo Normal"
    else:
        score -= 5
        estado_volumen = "Volumen de Consolidación"
        
    # Descuento saludable desde máximos
    if 8.0 <= pct_caida <= 32.0:
        score += 10
    elif pct_caida > 32.0:
        score += 5
        
    if fng and fng.get('valor', 50) <= 30:
        score += 5

    # --- PILAR 5: MARKET CAP REAL ($30M-$300M) + MIX RATIO MCAP/FDV (>= 45% ANTI-DILUCIÓN VC) ---
    market_cap = float(datos.get('market_cap') or 0.0)
    if market_cap <= 0.0:
        market_cap = FALLBACK_MARKET_CAPS_USD.get(simbolo_chk, 1_000_000_000.0)
    volumen_24h = float(datos.get('volumen_24h_usdt') or 0.0)
    fdv_sano = (mcap_fdv_ratio >= UMBRAL_MIN_MCAP_FDV)
    if not fdv_sano:
        score -= 4
        
    bloqueado_cuchillo_o_panico = (es_cuchillo_cayendo or regimen_volumen == "PÁNICO_VENTA")
    if es_memecoin:
        score = 0
    else:
        score = max(5, min(98, score))
        if bloqueado_cuchillo_o_panico:
            score = min(score, 72)

    es_gema_verificada = (UMBRAL_MCAP_MIN_GEMA <= market_cap < UMBRAL_MCAP_MAX_GEMA)
    tiene_liquidez_spot = (volumen_24h >= UMBRAL_VOL_MIN_INFINITA)
    perfil_cap_dinamico = 'gema_infinita' if es_gema_verificada else 'large_cap'

    req_infinita = 91 if penalizacion_btc_defensivo else 88
    req_exponencial = 88 if penalizacion_btc_defensivo else 85

    es_infinita = bool(
        (not es_memecoin)
        and (not bloqueado_cuchillo_o_panico)
        and es_gema_verificada
        and fdv_sano
        and tiene_liquidez_spot
        and score >= req_infinita
        and ratio_vol >= 1.05
        and rsi <= 62
    )
    es_exponencial = bool(
        (not es_memecoin)
        and (not bloqueado_cuchillo_o_panico)
        and (not es_infinita)
        and tiene_liquidez_spot
        and score >= req_exponencial
        and ratio_vol >= 1.05
        and rsi <= 66
    )

    pilares_detalle = {
        'pilar_1_sector_web3': (not es_memecoin),
        'pilar_1_defillama_tvl_usd': tvl_usd,
        'pilar_1_defillama_fees_24h_usd': fees_24h_usd,
        'pilar_1_traccion_defillama': traccion_defillama_ok,
        'pilar_1_origen_radar': origen_radar,
        'pilar_2_rsi_ok': (rsi <= 62 if es_gema_verificada else rsi <= 66) and (not es_cuchillo_cayendo),
        'pilar_2_piso_confirmado': piso_confirmado,
        'pilar_3_tendencia_sma': (precio >= sma_50 or precio >= sma_20),
        'pilar_3_regimen_btc': regimen_btc,
        'pilar_3_rs_alt_btc_7d': fuerza_relativa_btc,
        'pilar_4_volumen_spot': (ratio_vol >= 1.05 and tiene_liquidez_spot and regimen_volumen != "PÁNICO_VENTA"),
        'pilar_4_regimen_volumen': regimen_volumen,
        'pilar_5_market_cap_tier': ('GEMA_INFINITA ($30M-$300M)' if es_gema_verificada else 'LARGE_MID_CAP (>= $300M)'),
        'pilar_5_mcap_fdv_ratio': mcap_fdv_ratio,
        'pilar_5_fdv_sano': fdv_sano,
        'veto_memecoin': es_memecoin
    }
    
    # Persistencia de Punto de Partida (zona horaria oficial Perú GMT-5)
    ticker = datos['ticker']
    hoy_str = obtener_fecha_peru_str()
    
    if estado_radar and ticker in estado_radar and 'precio_inicio' in estado_radar[ticker]:
        precio_inicio = float(estado_radar[ticker]['precio_inicio'])
        fecha_inicio = estado_radar[ticker].get('fecha_inicio', hoy_str)
        ganancia_acumulada_inicio = ((precio - precio_inicio) / precio_inicio) * 100.0
    else:
        precio_inicio = precio
        fecha_inicio = hoy_str
        ganancia_acumulada_inicio = 0.0
        
    precision = 8 if precio < 0.0001 else (4 if precio < 1.0 else 2)
    rango_compra_min = round(precio * 0.97, precision)
    rango_compra_max = round(precio * 1.015, precision)
    target_1 = round(precio * 1.15, precision) # +15%
    target_2 = round(precio * 1.35, precision) # +35%
    target_3 = round(precio * 1.50, precision) # +50%
    target_4 = round(precio * 1.75, precision) # +75%
    target_5 = round(precio * 2.00, precision) # +100% (2x)

    # MIX Escudo Stop Loss (Modo Semi-Auto): Volatilidad real ATR-14 (1.5x Large/Mid, 1.75x Gemas; límites 4.5%-12%)
    if atr_pct > 0.0:
        atr_mult = 1.75 if es_gema_verificada else 1.50
        max_sl_cap = 12.0 if es_gema_verificada else 10.0
        stop_loss_pct = round(max(4.5, min(max_sl_cap, atr_pct * atr_mult)), 1)
    else:
        stop_loss_pct = 6.0 if es_infinita else (5.0 if es_exponencial else 6.0)
    stop_loss = round(precio * (1.0 - (stop_loss_pct / 100.0)), precision)
    
    return {
        **datos,
        'score': score,
        'perfil_cap': perfil_cap_dinamico,
        'perfil_cap_catalogo': perfil_cap,
        'market_cap': market_cap,
        'mcap_fdv_ratio': mcap_fdv_ratio,
        'fdv_sano': fdv_sano,
        'tvl_usd': tvl_usd,
        'fees_24h_usd': fees_24h_usd,
        'fees_30d_usd': fees_30d_usd,
        'traccion_defillama_ok': traccion_defillama_ok,
        'es_radar_dinamico': es_radar_dinamico,
        'origen_radar': origen_radar,
        'regimen_btc': regimen_btc,
        'regimen_btc_detalle': ctx_btc.get('detalle', ''),
        'fuerza_relativa_btc': fuerza_relativa_btc,
        'estado_piso': estado_piso,
        'bloqueado_cuchillo_o_panico': bloqueado_cuchillo_o_panico,
        'es_infinita': es_infinita,
        'es_exponencial': es_exponencial,
        'es_memecoin_vetada': es_memecoin,
        'pilares_detalle': pilares_detalle,
        'precio_inicio': precio_inicio,
        'fecha_inicio': fecha_inicio,
        'ganancia_acumulada_inicio': ganancia_acumulada_inicio,
        'estado_rsi': estado_rsi,
        'estado_tendencia': estado_tendencia,
        'estado_volumen': estado_volumen,
        'rango_compra_min': rango_compra_min,
        'rango_compra_max': rango_compra_max,
        'target_1': target_1,
        'target_2': target_2,
        'target_3': target_3,
        'target_4': target_4,
        'target_5': target_5,
        'stop_loss': stop_loss,
        'stop_loss_pct': stop_loss_pct
    }

# ======================================================================================
# FORMATO OFICIAL COMPACTO DE ALERTAS PARA TELEGRAM (EXACTAMENTE 2 ENLACES)
# ======================================================================================

def formatear_mensaje_compra_temprana(analisis):
    """
    Genera el mensaje compacto oficial para Carlos adaptado según sea
    Oportunidad Infinita (LILA), Exponencial (CIAN) o Compra Regular (VERDE).
    Totalmente blindado contra claves faltantes, None o tipos inesperados.
    """
    try:
        if not isinstance(analisis, dict):
            analisis = {}
            
        simbolo = str(analisis.get('simbolo') or 'N/A')
        nombre = str(analisis.get('nombre') or simbolo)
        
        try:
            precio_actual = float(analisis.get('precio_actual') or 0.0)
        except (ValueError, TypeError):
            precio_actual = 0.0
            
        try:
            cambio_24h = float(analisis.get('cambio_24h') or 0.0)
        except (ValueError, TypeError):
            cambio_24h = 0.0
            
        signo_dia = "+" if cambio_24h >= 0 else ""
        es_inf = bool(analisis.get('es_infinita', False))
        es_exp = bool(analisis.get('es_exponencial', False))
        
        p_actual_str = formatear_precio(precio_actual)
        p_inicio_str = formatear_precio(analisis.get('precio_inicio') or precio_actual)
        rango_min_str = formatear_precio(analisis.get('rango_compra_min') or (precio_actual * 0.97))
        rango_max_str = formatear_precio(analisis.get('rango_compra_max') or (precio_actual * 1.015))
        target_1_str = formatear_precio(analisis.get('target_1') or (precio_actual * 1.15))
        target_2_str = formatear_precio(analisis.get('target_2') or (precio_actual * 1.35))
        target_3_str = formatear_precio(analisis.get('target_3') or (precio_actual * 1.50))
        target_4_str = formatear_precio(analisis.get('target_4') or (precio_actual * 1.75))
        target_5_str = formatear_precio(analisis.get('target_5') or (precio_actual * 2.00))
        stop_loss_str = formatear_precio(analisis.get('stop_loss') or (precio_actual * 0.94))
        sl_pct_val = float(analisis.get('stop_loss_pct') or 6.0)
        atr_pct_val = float(analisis.get('atr_pct') or 0.0)
        sl_etiqueta = f"ATR-14 (-{sl_pct_val:.1f}%)" if atr_pct_val > 0 else f"(-{sl_pct_val:.1f}%)"
        fdv_ratio_pct = int(round(float(analisis.get('mcap_fdv_ratio') or 0.70) * 100))
        reg_btc_lbl = str(analisis.get('regimen_btc') or 'NEUTRAL')
        rs_btc_val = float(analisis.get('fuerza_relativa_btc') or 0.0)
        piso_lbl = str(analisis.get('estado_piso') or '✓ Piso confirmado')
        vol_reg_lbl = str(analisis.get('regimen_volumen') or 'NORMAL')
        es_dinamico_msg = bool(analisis.get('es_radar_dinamico', False))
        tvl_msg = float(analisis.get('tvl_usd') or 0.0)
        fees24_msg = float(analisis.get('fees_24h_usd') or 0.0)
        bloque_defillama = (
            f"• 🦙 *DeFiLlama On-Chain:* TVL *{_formatear_usd_corto(tvl_msg)}* | Ingresos/Fees 24h: *{_formatear_usd_corto(fees24_msg)}*\n"
            if (tvl_msg > 0 or fees24_msg > 0) else ""
        )
        etiqueta_origen_msg = "🚀 *[RADAR DINÁMICO BINANCE SPOT + DEFILLAMA]*\n" if es_dinamico_msg else ""
        
        try:
            ratio_vol = float(analisis.get('ratio_volumen') or 1.0)
        except (ValueError, TypeError):
            ratio_vol = 1.0
            
        vol_pct = int(round((ratio_vol - 1.0) * 100))
        vol_str = f"{vol_pct:+d}%"
        
        # Punto de Partida
        fecha_actual_peru = obtener_fecha_peru_str()
        fecha_hora_alerta = obtener_fecha_hora_peru_str()
        bloque_tendencia = f"🔄 *Actualización de Mercado:* {analisis.get('nota_cambio_tendencia')}\n\n" if analisis.get('nota_cambio_tendencia') else ""
        
        try:
            mcap_val = float(analisis.get('market_cap') or 0.0)
        except (ValueError, TypeError):
            mcap_val = 0.0
            
        if mcap_val >= 1_000_000_000:
            mcap_str = f"${mcap_val / 1_000_000_000:.2f}B USD"
        elif mcap_val >= 1_000_000:
            mcap_str = f"${mcap_val / 1_000_000:.1f}M USD"
        elif mcap_val > 0:
            mcap_str = f"${mcap_val:,.0f} USD"
        else:
            mcap_str = "No disponible" 
        
        fecha_inicio_val = str(analisis.get('fecha_inicio') or fecha_actual_peru)
        try:
            ganancia_acum = float(analisis.get('ganancia_acumulada_inicio') or 0.0)
        except (ValueError, TypeError):
            ganancia_acum = 0.0
            
        if fecha_inicio_val == fecha_actual_peru:
            detalle_partida = f"{fecha_inicio_val} a {p_inicio_str} USDT ({signo_dia}{cambio_24h:.1f}% hoy con {vol_str} de volumen en Binance)."
        else:
            detalle_partida = f"{fecha_inicio_val} a {p_inicio_str} USDT (Cotiza hoy en {p_actual_str} USDT, {ganancia_acum:+.1f}% acumulado)."
        
        binance_url = str(analisis.get('binance_url') or f"https://www.binance.com/es/trade/{simbolo}_USDT?type=spot")
        tradingview_url = str(analisis.get('tradingview_url') or f"https://es.tradingview.com/chart/?symbol=BINANCE:{simbolo}USDT")
        sector_val = str(analisis.get('sector') or 'Web3 / Criptomonedas')
        try:
            score_val = int(analisis.get('score') or 80)
        except (ValueError, TypeError):
            score_val = 80
        
        if es_inf:
            msg = f"""🔮 🚀 *OPORTUNIDAD DE COMPRA INFINITA - {simbolo}* 🚀 🔮
{etiqueta_origen_msg}📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)

🪙 *Activo:* {nombre} ({simbolo}/USDT)
⚙️ *Sector:* {sector_val}
🔥 *Diagnóstico:* 5 Pilares Web3 + Trader Profesional | Score {score_val}/100 | BTC {reg_btc_lbl}

📊 *ENLACES OFICIALES:*
• 🟡 *Binance Spot (Comprar):* {binance_url}
• 📈 *TradingView (Gráfico en Vivo):* {tradingview_url}

{bloque_tendencia}📝 *Explicación para Carlos (5 Pilares Web3 + Trader Profesional):*
Carlos, *{nombre} ({simbolo})* supera los **5 Pilares Web3 + Trader Profesional**:
• 💎 *Pilar 5 — Market Cap & FDV:* {mcap_str} ($30M–$300M) | Ratio `MCap/FDV`: *{fdv_ratio_pct}%* (sin trampa VC).
• ⚡ *Pilares 2-4 MIX:* {piso_lbl} | ALT/BTC 7d: *{rs_btc_val:+.1f}%* | Volumen: *{ratio_vol:.2f}x ({vol_reg_lbl})*.
{bloque_defillama}• 📍 *Punto de Partida:* {detalle_partida}
• 🔮 *Proyección:* Potencial Asimétrico Abierto Infinito estilo gema temprana (+500% a +10,000%+).

🎯 *Tus Metas y Proyecciones:*
• 🚀 *Target 1 (+15% Inicial):* {target_1_str} USDT
• 🏆 *Target 2 (+35%):* {target_2_str} USDT
• 💎 *Target 3 (+50%):* {target_3_str} USDT
• 👑 *Target 4 (+75%) & Target 5 (+100% 2X):* {target_4_str} / {target_5_str} USDT
• 🛑 *Stop Loss Sugerido {sl_etiqueta}:* {stop_loss_str} USDT
• 💰 *Rango de Entrada:* {rango_min_str} - {rango_max_str} USDT

🛡️ *Estrategia Trailing Stop (Modo Semi-Automático):*
Al alcanzar Target 1 (+15%), BOTCDA te alerta para subir tu Stop Loss a Break-Even (0% riesgo) con el botón `[NUEVO STOP LOSS]` y acompañar toda la subida.

_Sistema Predictivo — 5 Pilares Web3 + Trader Profesional_"""
        elif es_exp:
            msg = f"""💎 🚀 *OPORTUNIDAD DE COMPRA EXPONENCIAL - {simbolo}* 🚀 💎
{etiqueta_origen_msg}📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)

🪙 *Activo:* {nombre} ({simbolo}/USDT)
⚙️ *Sector:* {sector_val}
🔥 *Diagnóstico:* 5 Pilares Web3 + Trader Profesional | Score {score_val}/100 | BTC {reg_btc_lbl}

📊 *ENLACES OFICIALES:*
• 🟡 *Binance Spot (Comprar):* {binance_url}
• 📈 *TradingView (Gráfico en Vivo):* {tradingview_url}

{bloque_tendencia}📝 *Explicación para Carlos (5 Pilares Web3 + Trader Profesional):*
Carlos, *{nombre} ({simbolo})* supera los **5 Pilares Web3 + Trader Profesional**:
• 🏛️ *Pilar 5 — Market Cap & FDV:* {mcap_str} (≥ $300M Large/Mid Cap) | Ratio `MCap/FDV`: *{fdv_ratio_pct}%*.
• ⚡ *Pilares 2-4 MIX:* {piso_lbl} | ALT/BTC 7d: *{rs_btc_val:+.1f}%* | Volumen: *{ratio_vol:.2f}x ({vol_reg_lbl})*.
{bloque_defillama}• 📍 *Punto de Partida:* {detalle_partida}
• 🚀 *Proyección:* Ciclo alcista institucional seguro con potencial de duplicación (+100% / 2X).

🎯 *Tus Metas y Proyecciones:*
• 🚀 *Target 1 (+15%):* {target_1_str} USDT
• 🏆 *Target 2 (+35%):* {target_2_str} USDT
• 💎 *Target 3 (+50% Super-Ciclo):* {target_3_str} USDT
• 👑 *Target 4 (+75%) & Target 5 (+100% 2X):* {target_4_str} / {target_5_str} USDT
• 🛑 *Stop Loss Sugerido {sl_etiqueta}:* {stop_loss_str} USDT
• 💰 *Rango de Entrada:* {rango_min_str} - {rango_max_str} USDT

🛡️ *Estrategia Trailing Stop (Modo Semi-Automático):*
Al alcanzar Target 1 (+15%), subes tu Stop Loss a Break-Even (0% riesgo) y dejas correr la posición hacia las metas superiores.

_Sistema Predictivo — 5 Pilares Web3 + Trader Profesional_"""
        else:
            msg = f"""🟢 *OPORTUNIDAD DE COMPRA TEMPRANA - {simbolo}* 🟢
{etiqueta_origen_msg}📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)

🪙 *Activo:* {nombre} ({simbolo}/USDT)
⚙️ *Sector:* {sector_val}
📊 *Diagnóstico:* 5 Pilares Web3 + Trader Profesional (Score {score_val}/100 | BTC {reg_btc_lbl})

📊 *ENLACES OFICIALES:*
• 🟡 *Binance Spot (Comprar):* {binance_url}
• 📈 *TradingView (Gráfico en Vivo):* {tradingview_url}

{bloque_tendencia}📝 *Explicación para Carlos (5 Pilares Web3 + Trader Profesional):*
Carlos, te recomiendo entrar en *{nombre} ({simbolo})* ({piso_lbl} | ALT/BTC 7d {rs_btc_val:+.1f}% | MCap/FDV {fdv_ratio_pct}%).
{bloque_defillama}• 📍 *Punto de Partida:* {detalle_partida}
• 🚀 *Proyección:* Tendencia alcista estimada con potencial de subida de hasta *+35%* en 1 a 3 meses.

🎯 *Tus Metas y Proyecciones:*
• 🚀 *Target 1 (+15% en 7-21 días):* {target_1_str} USDT
• 🏆 *Target 2 (+35% en 1-3 meses):* {target_2_str} USDT
• 🛑 *Stop Loss Sugerido {sl_etiqueta}:* {stop_loss_str} USDT
• 💰 *Rango de Entrada Sugerido:* {rango_min_str} - {rango_max_str} USDT

📚 *Guía Rápida de Operación (Modo Semi-Auto):*
• *Target 1:* Ganancia a corto plazo para subir SL a Break-Even (0% riesgo).
• *Target 2:* Ganancia a mediano plazo para capturar el ciclo.
• *Stop Loss ATR-14:* Protección adaptada a la volatilidad real del activo ({sl_etiqueta}).

_Sistema Predictivo — 5 Pilares Web3 + Trader Profesional_"""

        return msg
    except Exception as e_formato:
        print(f"⚠️ [AVISO FORMATEADOR]: Error formateando mensaje: {e_formato}")
        simbolo = str(analisis.get('simbolo') or 'CRYPTO')
        p_act = formatear_precio(analisis.get('precio_actual') or 0.0)
        return f"🟢 *OPORTUNIDAD DE COMPRA TEMPRANA - {simbolo}*\n• Precio Actual: {p_act} USDT\n• Score: {analisis.get('score', 80)}/100\n_Sistema Predictivo Multisectorial - Web3 Crypto_"

# ======================================================================================
# EJECUTOR DEL RADAR MULTISECTORIAL (TOP 5 PICKS CON SCORE >= 75)
# ======================================================================================

def determinar_tipo_oportunidad_crypto(analisis):
    """
    Determina la jerarquía de la oportunidad Web3:
    - Nivel 3: COMPRA_INFINITA (Gemas tempranas con asimetría abierta)
    - Nivel 2: COMPRA_EXPONENCIAL (Large caps con confluencia institucional)
    - Nivel 1: COMPRA_TEMPRANA (Entrada favorable, score >= 75)
    """
    if analisis.get('es_memecoin_vetada'):
        return 'VETADO_MEMECOIN', 0
    if analisis.get('es_infinita'):
        return 'COMPRA_INFINITA', 3
    elif analisis.get('es_exponencial'):
        return 'COMPRA_EXPONENCIAL', 2
    else:
        return 'COMPRA_TEMPRANA', 1

def debe_notificar_oportunidad(ticker_o_analisis, score=None, estado_radar=None):
    """
    Filtro inteligente anti-spam por CONDICIÓN / JERARQUÍA INSTITUCIONAL:
    - Si el activo es nuevo en el radar: SE NOTIFICA.
    - Si la condición CAMBIA (VARÍA):
        * SUBIDA (UPGRADE): Temprana -> Exponencial/Infinita, o Exponencial -> Infinita: SE NOTIFICA.
        * BAJADA (DOWNGRADE / Enfriamiento de tendencia): Infinita -> Exponencial/Temprana, o Exponencial -> Temprana: SE NOTIFICA.
          (Carlos: "Cuando cambia de condición, sea de subida o de bajada, tiene que mostrarse porque es la tendencia que está bajando el mercado").
    - Si la condición ES IGUAL:
        * Si ya se alertó en esa misma condición, NO SE REPITE (Silenciada por anti-spam).
    """
    if isinstance(ticker_o_analisis, dict):
        analisis = ticker_o_analisis
        ticker = analisis.get('ticker')
        score = analisis.get('score', 0)
    else:
        ticker = ticker_o_analisis
        analisis = {'ticker': ticker, 'score': score}
        
    if estado_radar is None:
        estado_radar = {}
        
    tipo_actual, nivel_actual = determinar_tipo_oportunidad_crypto(analisis)
    
    # 1. Si no existe en el radar previo -> Oportunidad completamente nueva
    if ticker not in estado_radar:
        return True, f"Nueva oportunidad detectada ({tipo_actual}, Score {score})"
        
    registro = estado_radar[ticker]
    tipo_previo = registro.get('tipo_oportunidad')
    nivel_previo = registro.get('nivel_prioridad')
    ultimo_score = registro.get('score', 0)
    
    # Inferencia retrocompatible si el registro JSON anterior no tenía guardado 'tipo_oportunidad'
    if not tipo_previo:
        if ultimo_score >= 88 and registro.get('es_infinita'):
            tipo_previo, nivel_previo = 'COMPRA_INFINITA', 3
        elif ultimo_score >= 85:
            tipo_previo, nivel_previo = 'COMPRA_EXPONENCIAL', 2
        else:
            tipo_previo, nivel_previo = 'COMPRA_TEMPRANA', 1
    if nivel_previo is None:
        nivel_previo = 3 if tipo_previo == 'COMPRA_INFINITA' else (2 if tipo_previo == 'COMPRA_EXPONENCIAL' else 1)

    # 2. EVALUACIÓN DE VARIACIÓN DE CONDICIÓN:
    # A) SUBIDA (UPGRADE)
    if nivel_actual > nivel_previo:
        return True, f"Cambio de condición (SUBIDA): {tipo_previo} ➔ {tipo_actual} (Score {score})"
        
    # B) BAJADA DE TENDENCIA (DOWNGRADE)
    if nivel_actual < nivel_previo:
        return True, f"Cambio de condición (BAJADA DE TENDENCIA): {tipo_previo} ➔ {tipo_actual} (Score {score})"
        
    # C) MISMA CONDICIÓN (IDÉNTICA)
    return False, f"Condición {tipo_actual} sin variación respecto a la ya alertada. Silenciada para evitar spam duplicado."
def ejecutar_radar_crypto(estado, notificar_telegram=True, notificar_whatsapp=None):
    """Escanea los 9 sectores estratégicos Web3 + Radar Dinámico de todo Binance Spot cruzado con DeFiLlama TVL/Ingresos (0 memecoins) bajo los 5 Pilares Web3 + Trader Profesional"""
    if notificar_whatsapp is not None:
        notificar_telegram = notificar_whatsapp
    fng = obtener_sentimiento_mercado_fng()
    fng_val = fng.get('valor', 50)
    fng_cls = fng.get('clasificacion', 'Neutral')
    
    print("\n" + "="*85)
    print(" 🏛️  SISTEMA PREDICTIVO CRIPTO — 5 PILARES WEB3 + TRADER PROFESIONAL (RADAR DINÁMICO)")
    print(f" 📅  Fecha y Hora: {obtener_fecha_hora_peru_str()} (GMT-5)  |  📊  Sentimiento: {fng_val}/100 ({fng_cls})")
    print("="*85 + "\n")
    
    estado_radar = estado.get("radar_ia", {})
    resultados = []
    keys_universo = list(UNIVERSO_CRYPTO.keys())
    # Garantizar BTCUSDT primero para evaluar el Régimen BTC en vivo antes de las altcoins (MIX Pilar 3)
    if 'BTCUSDT' in keys_universo:
        keys_universo.remove('BTCUSDT')
        keys_universo.insert(0, 'BTCUSDT')
    ctx_btc = {'regimen': 'NEUTRAL', 'ret_7d': 0.0, 'detalle': 'BTC NEUTRAL'}

    # MIX Entrega 2: Cargar métricas reales on-chain de DeFiLlama (TVL + Ingresos/Fees 24h/30d) y detectar candidatos quirúrgicos en TODO Binance Spot
    print(" 🦙 Consultando métricas on-chain en DeFiLlama (TVL + Ingresos/Fees reales) y escaneando todo Binance Spot...")
    metricas_dl = obtener_metricas_defillama()
    candidatos_dinamicos = escanear_candidatos_dinamicos_binance(metricas_dl)
    if candidatos_dinamicos:
        cands_syms = ", ".join(c['simbolo'] for c in candidatos_dinamicos)
        print(f" 🚀 Radar Dinámico Binance Spot + DeFiLlama: +{len(candidatos_dinamicos)} candidatos quirúrgicos ({cands_syms})")
    else:
        print(" ℹ️  Radar Dinámico Binance Spot + DeFiLlama: 0 candidatos extra con liquidez ≥ $5M y tracción TVL/Fees en este ciclo.")

    cola_escaneo = [(tk, None) for tk in keys_universo] + [(c['ticker'], c) for c in candidatos_dinamicos]
    total_activos = len(cola_escaneo)
    print(f" 🔄 Procesando {total_activos} activos ({len(keys_universo)} Web3 Base + {len(candidatos_dinamicos)} Radar Dinámico) bajo 5 Pilares Web3 + Trader Profesional:")
    
    for idx, (ticker, meta_din) in enumerate(cola_escaneo, 1):
        simbolo = UNIVERSO_CRYPTO[ticker]['simbolo'] if ticker in UNIVERSO_CRYPTO else meta_din['simbolo']
        
        # Barra de progreso dinámica en consola
        porcentaje = int((idx / total_activos) * 100)
        longitud_barra = 28
        llenos = int(longitud_barra * idx // total_activos)
        barra = '=' * llenos + ('-' * (longitud_barra - llenos))
        sys.stdout.write(f"\r    Progreso: [{barra}] {porcentaje:>3}% ({idx:>2}/{total_activos}) [{simbolo:^8}]")
        sys.stdout.flush()
        
        datos = obtener_datos_mercado_crypto(ticker, meta_dinamica=meta_din, metricas_dl=metricas_dl)
        if datos['exito']:
            if ticker == 'BTCUSDT':
                ctx_btc = evaluar_regimen_btc(datos)
            analisis = analizar_oportunidad_crypto(datos, estado_radar, fng, ctx_btc=ctx_btc)
            resultados.append(analisis)
            
    sys.stdout.write("\n\n")
    sys.stdout.flush()
    
    # Ordenar priorizando Oportunidades Infinitas primero, luego Exponenciales y luego por Score descendente
    resultados.sort(key=lambda x: (2 if x.get('es_infinita') else (1 if x.get('es_exponencial') else 0), x['score']), reverse=True)
    
    # Procesar alertas de Telegram del TOP 5 de Oportunidades (Score >= 75 y sin bloqueo cuchillo/pánico)
    mejores_oportunidades = [r for r in resultados if r['score'] >= 75 and not r.get('bloqueado_cuchillo_o_panico')][:5]
    alertas_enviadas = 0
    
    if mejores_oportunidades:
        for r in mejores_oportunidades:
            if notificar_telegram:
                debe_enviar, motivo_filtro = debe_notificar_oportunidad(r, r['score'], estado_radar)
                if debe_enviar:
                    if "Cambio de condición" in motivo_filtro:
                        r['nota_cambio_tendencia'] = motivo_filtro
                    try:
                        msg = formatear_mensaje_compra_temprana(r)
                        exito = enviar_alerta_telegram(msg)
                    except Exception as e_alert:
                        print(f"    ❌ [ERROR ALERTA {r.get('ticker', 'N/A')}]: {e_alert}")
                        exito = False
                        
                    if exito:
                        tipo_op, nivel_op = determinar_tipo_oportunidad_crypto(r)
                        fecha_hora_reg = obtener_fecha_hora_peru_str()
                        fecha_reg = obtener_fecha_peru_str()
                        if r['ticker'] not in estado_radar:
                            estado_radar[r['ticker']] = {
                                'ticker': r['ticker'],
                                'tipo_oportunidad': tipo_op,
                                'nivel_prioridad': nivel_op,
                                'precio_inicio': r['precio_actual'],
                                'precio_alerta': r['precio_actual'],
                                'fecha_inicio': fecha_reg,
                                'fecha_hora': fecha_hora_reg,
                                'score': r['score']
                            }
                        else:
                            estado_radar[r['ticker']]['tipo_oportunidad'] = tipo_op
                            estado_radar[r['ticker']]['nivel_prioridad'] = nivel_op
                            estado_radar[r['ticker']]['fecha_hora'] = fecha_hora_reg
                            estado_radar[r['ticker']]['score'] = r['score']
                            estado_radar[r['ticker']]['precio_alerta'] = r['precio_actual']
                            
                        alertas_enviadas += 1
                        print(f"    📢 [ALERTA TELEGRAM ENVIADA]: {r['ticker']} ({tipo_op}) -> {motivo_filtro}")
                else:
                    print(f"    ℹ️  [ANTI-SPAM CRIPTO]: {r['ticker']} -> {motivo_filtro}")
                        
        if alertas_enviadas > 0:
            estado["radar_ia"] = estado_radar
            guardar_estado(estado)
            
    return resultados

# ======================================================================================
# SEGUIMIENTO DE PORTAFOLIO Y ALERTAS DE VENTA (MIS COMPRAS EN BINANCE SPOT)
# ======================================================================================

def leer_credenciales_binance():
    """Lee las API keys de Binance (con permisos de Solo Lectura) si están configuradas"""
    key = os.environ.get("BINANCE_API_KEY")
    secret = os.environ.get("BINANCE_API_SECRET")
    if key and secret:
        return key, secret
        
    rutas = [
        os.path.join(DIRECTORIO_BASE, "credenciales_binance.txt"),
        os.path.join(DIRECTORIO_BASE, "binance_credenciales.txt"),
        "credenciales_binance.txt"
    ]
    for r in rutas:
        if os.path.exists(r):
            try:
                with open(r, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("BINANCE_API_KEY="):
                            key = line.split("=", 1)[1].strip()
                        elif line.startswith("BINANCE_API_SECRET="):
                            secret = line.split("=", 1)[1].strip()
                if key and secret:
                    return key, secret
            except Exception:
                pass
    return key, secret

def obtener_posiciones_reales_binance(api_key, api_secret):
    """
    Consulta directamente el saldo y compras reales de la billetera Spot de Binance de Carlos.
    Requiere una API Key con permisos ÚNICAMENTE de consulta/lectura (sin retiros ni trading).
    """
    if not api_key or not api_secret or "REEMPLAZAR" in api_key or "REEMPLAZAR" in api_secret:
        return None
        
    try:
        import hmac
        import hashlib
        ts = int(time.time() * 1000)
        qs = f"timestamp={ts}"
        sig = hmac.new(api_secret.encode('utf-8'), qs.encode('utf-8'), hashlib.sha256).hexdigest()
        url = f"https://api.binance.com/api/v3/account?{qs}&signature={sig}"
        req = urllib.request.Request(url, headers={'X-MBX-APIKEY': api_key, 'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            balances = data.get('balances', [])
            
        posiciones = []
        for b in balances:
            asset = b['asset']
            total = float(b['free']) + float(b['locked'])
            if asset in ['USDT', 'USD', 'BUSD', 'USDC'] or total <= 0:
                continue
                
            ticker = f"{asset}USDT"
            p_actual = obtener_precio(ticker)
            if p_actual and (total * p_actual) >= 2.0: # Saldo relevante mayor a $2 USD
                p_compra = p_actual
                try:
                    ts_tr = int(time.time() * 1000)
                    qs_tr = f"symbol={ticker}&limit=5&timestamp={ts_tr}"
                    sig_tr = hmac.new(api_secret.encode('utf-8'), qs_tr.encode('utf-8'), hashlib.sha256).hexdigest()
                    url_tr = f"https://api.binance.com/api/v3/myTrades?{qs_tr}&signature={sig_tr}"
                    req_tr = urllib.request.Request(url_tr, headers={'X-MBX-APIKEY': api_key, 'User-Agent': 'Mozilla/5.0'})
                    with urllib.request.urlopen(req_tr, timeout=4) as rtr:
                        trades = json.loads(rtr.read().decode('utf-8'))
                        compras_reales = [t for t in trades if t.get('isBuyer', True)]
                        if compras_reales:
                            p_compra = float(compras_reales[-1]['price'])
                except Exception:
                    pass
                    
                posiciones.append({
                    "ticker": ticker,
                    "nombre": asset,
                    "precio_compra": p_compra,
                    "cantidad": total,
                    "fecha_compra": obtener_fecha_peru_str(),
                    "target_1_pct": 15.0,
                    "target_2_pct": 35.0,
                    "stop_loss_pct": 8.0,
                    "activo": True
                })
        return posiciones
    except Exception:
        return None

def evaluar_alertas_portafolio(estado, notificar_telegram=True, notificar_whatsapp=None):
    """
    Monitorea compras reales de Carlos en Binance Spot con gestión institucional de
    Trailing Stop Loss (Stop Loss Dinámico) y captura de Megatendencias (Target 1 a Target 4).
    Detecta automáticamente las compras reales vía API de Solo Lectura (si está configurada),
    o mediante mis_compras_crypto.json como respaldo. Envía alertas vía Telegram.
    """
    if notificar_whatsapp is not None:
        notificar_telegram = notificar_whatsapp
    b_key, b_secret = leer_credenciales_binance()
    compras_auto = obtener_posiciones_reales_binance(b_key, b_secret) if (b_key and b_secret) else None
    
    if compras_auto is not None and len(compras_auto) > 0:
        compras = compras_auto
    else:
        datos_compras = cargar_mis_compras()
        compras = datos_compras.get("compras", [])
        
    if not compras:
        return
        
    # Anti-duplicación Fase 2: omitir símbolos que ya vigila el Centinela Vivo (cada 3s) inyectado por BOTCDA
    simbolos_centinela_vivo = set()
    for ruta_h in [
        os.path.join(DIRECTORIO_BASE, "botcda_cloud_handoff.json"),
        "botcda_cloud_handoff.json",
        os.path.join(os.path.dirname(DIRECTORIO_BASE), "botcda_cloud_handoff.json"),
    ]:
        if os.path.exists(ruta_h):
            try:
                with open(ruta_h, "r", encoding="utf-8") as fh:
                    hd = json.load(fh)
                    if hd.get("activo"):
                        for hp in (hd.get("posiciones") or []):
                            sym_h = str(hp.get("symbol", "")).upper().strip()
                            if sym_h:
                                simbolos_centinela_vivo.add(sym_h)
                                simbolos_centinela_vivo.add(sym_h.replace("USDT", ""))
            except Exception:
                pass

    estado_ventas = estado.get("portafolio_ventas", {})
    cambio_guardado = False
    
    for c in compras:
        if not c.get("activo", True):
            continue
            
        ticker = c['ticker']
        if ticker.upper() in simbolos_centinela_vivo or ticker.upper().replace("USDT", "") in simbolos_centinela_vivo:
            print(f"[INFO] {ticker} vigilado actualmente por Centinela Vivo (3s). Omitiendo duplicado en ciclo 5m.")
            continue
        simbolo = ticker.replace("USDT", "")
        nombre = c.get('nombre', simbolo)
        precio_compra = float(c['precio_compra'])
        cantidad = float(c.get('cantidad', 1.0))
        fecha_compra = c.get('fecha_compra', 'Reciente')
        
        target_1_pct = float(c.get('target_1_pct', 15.0))
        target_2_pct = float(c.get('target_2_pct', 35.0))
        target_3_pct = float(c.get('target_3_pct', 50.0))
        target_4_pct = float(c.get('target_4_pct', 75.0))
        target_5_pct = float(c.get('target_5_pct', 100.0))
        stop_loss_pct = float(c.get('stop_loss_pct', 8.0))
        
        precision = 8 if precio_compra < 0.0001 else (4 if precio_compra < 1.0 else 2)
        precio_t1 = round(precio_compra * (1 + target_1_pct / 100.0), precision)
        precio_t2 = round(precio_compra * (1 + target_2_pct / 100.0), precision)
        precio_t3 = round(precio_compra * (1 + target_3_pct / 100.0), precision)
        precio_t4 = round(precio_compra * (1 + target_4_pct / 100.0), precision)
        precio_t5 = round(precio_compra * (1 + target_5_pct / 100.0), precision)
        precio_sl_inicial = round(precio_compra * (1 - stop_loss_pct / 100.0), precision)
        
        precio_actual = obtener_precio(ticker)
        if precio_actual is None:
            continue
            
        ganancia_pct = ((precio_actual - precio_compra) / precio_compra) * 100.0
        ganancia_dolares = (precio_actual - precio_compra) * cantidad
        
        binance_url = f"https://www.binance.com/es/trade/{simbolo}_USDT"
        tradingview_url = f"https://es.tradingview.com/symbols/{ticker}/"
        
        print(f"[*] {simbolo} ({nombre}): Compra: {formatear_precio(precio_compra)} | Actual: {formatear_precio(precio_actual)} ({ganancia_pct:+.2f}%) | T1: {formatear_precio(precio_t1)} | T2: {formatear_precio(precio_t2)} | T3: {formatear_precio(precio_t3)} | T4: {formatear_precio(precio_t4)}")
        
        clave_t1 = f"{ticker}_target_1_{precio_compra}"
        clave_t2 = f"{ticker}_target_2_{precio_compra}"
        clave_t3 = f"{ticker}_target_3_{precio_compra}"
        clave_t4 = f"{ticker}_target_4_{precio_compra}"
        clave_t5 = f"{ticker}_target_5_{precio_compra}"
        clave_sl = f"{ticker}_stop_loss_{precio_compra}"
        
        # 1. ALERTA DE TARGET 1 (+15%): Asegurar ganancia o Mover Stop Loss a Break-Even ($0 pérdida)
        if precio_actual >= precio_t1 and clave_t1 not in estado_ventas:
            fecha_hora_alerta = obtener_fecha_hora_peru_str()
            msg = f"""📈 🚨 *ALERTA DE BENEFICIO - TARGET 1 ALCANZADO (+{target_1_pct:.0f}%)* 🚀
📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)

🪙 *Activo:* {nombre} ({simbolo}/USDT)
⚙️ *Sector:* Criptomonedas / Portafolio Activo

📊 *ENLACES OFICIALES:*
• 🟡 *Binance Spot:* {binance_url}
• 📈 *TradingView:* {tradingview_url}

📝 *Instrucción Estratégica para Carlos:*
Carlos, *{nombre} ({simbolo})* acaba de alcanzar tu **Target 1 (+{target_1_pct:.0f}%)**, cotizando en {formatear_precio(precio_actual)} USDT (+{ganancia_pct:.2f}%).

🎯 *Opciones de Ejecución:*
1️⃣ *Asegurar Parcial:* Vender 30% a 50% de tu posición para embolsar utilidades en USDT.
2️⃣ *Trailing Stop (Riesgo Cero):* Mover tu Stop Loss a tu **Precio de Entrada ({formatear_precio(precio_compra)} USDT)**. A partir de ahora tu operación tiene **0% de riesgo de pérdida** y puedes dejar correr el resto hacia el Target 2 (+35%).

🎯 *Siguientes Objetivos:*
• 🏆 *Target 2 (+{target_2_pct:.0f}%):* {formatear_precio(precio_t2)} USDT
• 🚀 *Target 3 (+{target_3_pct:.0f}%):* {formatear_precio(precio_t3)} USDT
• 💎 *Target 4 (+{target_4_pct:.0f}%):* {formatear_precio(precio_t4)} USDT

💰 *Resumen de tu Operación:*
• *Precio de Compra:* {formatear_precio(precio_compra)} USDT ({fecha_compra})
• *Precio Actual:* {formatear_precio(precio_actual)} USDT
• *Ganancia:* +{ganancia_pct:.2f}% (+{formatear_precio(ganancia_dolares)} USDT)

_Sistema Predictivo Multisectorial - Web3 Crypto_"""
            
            print(f"\n[TARGET 1 DETECTADO]\n{msg}\n")
            if notificar_telegram:
                try:
                    enviar_alerta_telegram(msg)
                except Exception as e_t1:
                    print(f"❌ Error al enviar alerta Telegram Target 1: {e_t1}")
            estado_ventas[clave_t1] = obtener_fecha_hora_peru_str()
            cambio_guardado = True
            
        # 2. ALERTA DE TARGET 2 (+35%): MEGATENDENCIA ALCISTA / Subir Trailing Stop a Target 1 (+15%)
        if precio_actual >= precio_t2 and clave_t2 not in estado_ventas:
            fecha_hora_alerta = obtener_fecha_hora_peru_str()
            msg = f"""🔥 🚨 *ALERTA DE SUPER-TENDENCIA - TARGET 2 ALCANZADO (+{target_2_pct:.0f}%)* 🏆
📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)

🪙 *Activo:* {nombre} ({simbolo}/USDT)
⚙️ *Sector:* Criptomonedas / Megatendencia Activa

📊 *ENLACES OFICIALES:*
• 🟡 *Binance Spot:* {binance_url}
• 📈 *TradingView:* {tradingview_url}

📝 *Instrucción Estratégica para Carlos:*
Carlos, *{nombre} ({simbolo})* superó tu **Target 2 (+{target_2_pct:.0f}%)**, cotizando en {formatear_precio(precio_actual)} USDT (+{ganancia_pct:.2f}%). El activo ha entrado en **Super-Tendencia Alcista**.

🎯 *Estrategia de Captura de Megatendencia (Efecto Tesla/Runner):*
• *No limites tus ganancias:* Para buscar el **Target 3 (+{target_3_pct:.0f}%)**, sube tu **Trailing Stop Loss a {formatear_precio(precio_t1)} USDT (Nivel Target 1)**.
• *Ganancia Blindada:* Si el mercado retrocede, el sistema te saca con **+{target_1_pct:.0f}% de ganancia neta garantizada**. ¡Si sigue subiendo, acompañas el despegue hacia el +50% y +75%!

🎯 *Próximas Metas:*
• 🚀 *Target 3 (+{target_3_pct:.0f}%):* {formatear_precio(precio_t3)} USDT
• 💎 *Target 4 (+{target_4_pct:.0f}%):* {formatear_precio(precio_t4)} USDT
• 👑 *Target 5 (+{target_5_pct:.0f}%):* {formatear_precio(precio_t5)} USDT

💰 *Rendimiento Acumulado:*
• *Precio de Compra:* {formatear_precio(precio_compra)} USDT
• *Ganancia Actual:* +{ganancia_pct:.2f}% (+{formatear_precio(ganancia_dolares)} USDT)

_Sistema Predictivo Multisectorial - Web3 Crypto_"""
            
            print(f"\n[TARGET 2 DETECTADO]\n{msg}\n")
            if notificar_telegram:
                try:
                    enviar_alerta_telegram(msg)
                except Exception as e_t2:
                    print(f"❌ Error al enviar alerta Telegram Target 2: {e_t2}")
            estado_ventas[clave_t2] = obtener_fecha_hora_peru_str()
            cambio_guardado = True
            
        # 3. ALERTA DE TARGET 3 (+50%): SÚPER-RENDIMIENTO / Subir Trailing Stop a Target 2 (+35%)
        if precio_actual >= precio_t3 and clave_t3 not in estado_ventas:
            fecha_hora_alerta = obtener_fecha_hora_peru_str()
            msg = f"""🚀 🚨 *ALERTA MULTI-BAGGER - TARGET 3 ALCANZADO (+{target_3_pct:.0f}%)* 💎
📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)

🪙 *Activo:* {nombre} ({simbolo}/USDT)
⚙️ *Sector:* Criptomonedas / Explosión Alcista

📊 *ENLACES OFICIALES:*
• 🟡 *Binance Spot:* {binance_url}
• 📈 *TradingView:* {tradingview_url}

📝 *Instrucción Estratégica para Carlos:*
Carlos, *{nombre} ({simbolo})* ha alcanzado tu **Target 3 (+{target_3_pct:.0f}%)**, cotizando en {formatear_precio(precio_actual)} USDT (+{ganancia_pct:.2f}%).

🎯 *Ajuste de Trailing Stop Loss:*
• Sube inmediatamente tu **Trailing Stop Loss a {formatear_precio(precio_t2)} USDT (Nivel Target 2)**.
• Has blindado un **+{target_2_pct:.0f}% de ganancia neta mínima en tu bolsillo**. Dejamos correr la posición hacia el **Target 4 (+{target_4_pct:.0f}%)** para maximizar el ciclo.

🎯 *Próximas Metas:*
• 💎 *Target 4 (+{target_4_pct:.0f}%):* {formatear_precio(precio_t4)} USDT
• 👑 *Target 5 (+{target_5_pct:.0f}%):* {formatear_precio(precio_t5)} USDT

💰 *Ganancia Acumulada:* +{ganancia_pct:.2f}% (+{formatear_precio(ganancia_dolares)} USDT)

_Sistema Predictivo Multisectorial - Web3 Crypto_"""
            
            print(f"\n[TARGET 3 DETECTADO]\n{msg}\n")
            if notificar_telegram:
                try:
                    enviar_alerta_telegram(msg)
                except Exception as e_t3:
                    print(f"❌ Error al enviar alerta Telegram Target 3: {e_t3}")
            estado_ventas[clave_t3] = obtener_fecha_hora_peru_str()
            cambio_guardado = True

        # 4. ALERTA DE TARGET 4 (+75%): DESPEGUE PARABÓLICO / Subir Trailing Stop a Target 3 (+50%)
        if precio_actual >= precio_t4 and clave_t4 not in estado_ventas:
            fecha_hora_alerta = obtener_fecha_hora_peru_str()
            msg = f"""💎 🚨 *ALERTA DE DESPEGUE PARABÓLICO - TARGET 4 ALCANZADO (+{target_4_pct:.0f}%)* 🌟
📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)

🪙 *Activo:* {nombre} ({simbolo}/USDT)
⚙️ *Sector:* Criptomonedas / Récord de Rendimiento

📝 *Instrucción Estratégica para Carlos:*
Carlos, *{nombre} ({simbolo})* ha alcanzado el **Target 4 (+{target_4_pct:.0f}%)** en {formatear_precio(precio_actual)} USDT (+{ganancia_pct:.2f}%).

🎯 *Ajuste de Trailing Stop Loss:*
• Sube tu **Trailing Stop Loss a {formatear_precio(precio_t3)} USDT (Nivel Target 3)**.
• Has asegurado un extraordinario **+{target_3_pct:.0f}% de ganancia neta garantizada** mientras dejas correr el activo hacia el **Target 5 (+{target_5_pct:.0f}%) (Duplicación 2x)**.

🎯 *Próxima Gran Meta:*
• 👑 *Target 5 (+{target_5_pct:.0f}% - 2x Capital):* {formatear_precio(precio_t5)} USDT

💰 *Rendimiento Acumulado:* +{ganancia_pct:.2f}% (+{formatear_precio(ganancia_dolares)} USDT)

_Sistema Predictivo Multisectorial - Web3 Crypto_"""
            
            print(f"\n[TARGET 4 DETECTADO]\n{msg}\n")
            if notificar_telegram:
                try:
                    enviar_alerta_telegram(msg)
                except Exception as e_t4:
                    print(f"❌ Error al enviar alerta Telegram Target 4: {e_t4}")
            estado_ventas[clave_t4] = obtener_fecha_hora_peru_str()
            cambio_guardado = True

        # 5. ALERTA DE TARGET 5 (+100% - DUPLICACIÓN 2x)
        if precio_actual >= precio_t5 and clave_t5 not in estado_ventas:
            fecha_hora_alerta = obtener_fecha_hora_peru_str()
            msg = f"""👑 🚨 *ALERTA HISTÓRICA 2X - TARGET 5 ALCANZADO (+{target_5_pct:.0f}%)* 🏆
📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)

🪙 *Activo:* {nombre} ({simbolo}/USDT)
⚙️ *Sector:* Criptomonedas / Duplicación de Capital (2X)

📝 *Instrucción Estratégica para Carlos:*
Carlos, *{nombre} ({simbolo})* ha **DUPLICADO SU VALOR (+100%)** cotizando en {formatear_precio(precio_actual)} USDT.

🎯 *Ajuste Defensivo:*
• Sube tu **Trailing Stop Loss a {formatear_precio(precio_t4)} USDT (Nivel Target 4)** para blindar **+{target_4_pct:.0f}% de ganancia garantizada**.

💰 *Rendimiento Acumulado:* +{ganancia_pct:.2f}% (+{formatear_precio(ganancia_dolares)} USDT)

_Sistema Predictivo Multisectorial - Web3 Crypto_"""
            
            print(f"\n[TARGET 5 DETECTADO]\n{msg}\n")
            if notificar_telegram:
                try:
                    enviar_alerta_telegram(msg)
                except Exception as e_t5:
                    print(f"❌ Error al enviar alerta Telegram Target 5: {e_t5}")
            estado_ventas[clave_t5] = obtener_fecha_hora_peru_str()
            cambio_guardado = True

        # 6. MEGATENDENCIA INFINITA: TARGETS DINÁMICOS T6 EN ADELANTE (Paso automático de +50%)
        paso_megatendencia_pct = float(c.get('paso_megatendencia_pct', 50.0))
        if ganancia_pct >= 150.0:
            n_extra = int((ganancia_pct - 100.0) // paso_megatendencia_pct)
            for idx_t in range(1, n_extra + 1):
                target_num = 5 + idx_t
                target_pct_actual = 100.0 + (idx_t * paso_megatendencia_pct)
                target_pct_previo = target_pct_actual - paso_megatendencia_pct
                
                precio_target_actual = round(precio_compra * (1 + target_pct_actual / 100.0), precision)
                precio_target_previo = round(precio_compra * (1 + target_pct_previo / 100.0), precision)
                clave_tn = f"{ticker}_target_{target_num}_{precio_compra}"
                
                if precio_actual >= precio_target_actual and clave_tn not in estado_ventas:
                    fecha_hora_alerta = obtener_fecha_hora_peru_str()
                    multiplicador = 1.0 + (target_pct_actual / 100.0)
                    msg = f"""💎 🚀 *ALERTA MEGATENDENCIA INFINITA - TARGET {target_num} ALCANZADO (+{target_pct_actual:.0f}% / {multiplicador:.1f}X)* 👑
📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)

🪙 *Activo:* {nombre} ({simbolo}/USDT)
⚙️ *Sector:* Criptomonedas / Megatendencia Parabólica Activa

📊 *ENLACES OFICIALES:*
• 🟡 *Binance Spot:* {binance_url}
• 📈 *TradingView:* {tradingview_url}

📝 *Instrucción Estratégica para Carlos:*
Carlos, *{nombre} ({simbolo})* continúa su rally exponencial y acaba de romper el **TARGET {target_num} (+{target_pct_actual:.0f}% / {multiplicador:.1f}X)** cotizando en {formatear_precio(precio_actual)} USDT (+{ganancia_pct:.2f}%).

🎯 *Ajuste Automático de Trailing Stop:*
• Sube tu **Trailing Stop Loss a {formatear_precio(precio_target_previo)} USDT (Nivel Target {target_num - 1})**.
• Has blindado **+{target_pct_previo:.0f}% de ganancia neta garantizada** en tu bolsillo mientras dejas correr el activo hacia el siguiente Target {target_num + 1} (+{target_pct_actual + paso_megatendencia_pct:.0f}%).

💰 *Rendimiento Acumulado:*
• *Precio de Entrada:* {formatear_precio(precio_compra)} USDT
• *Ganancia Actual:* +{ganancia_pct:.2f}% (+{formatear_precio(ganancia_dolares)} USDT)

_Sistema Predictivo Multisectorial - Web3 Crypto_"""

                    print(f"\n[TARGET {target_num} DETECTADO]\n{msg}\n")
                    if notificar_telegram:
                        try:
                            enviar_alerta_telegram(msg)
                        except Exception as e_tn:
                            print(f"❌ Error al enviar alerta Telegram Target {target_num}: {e_tn}")
                    estado_ventas[clave_tn] = obtener_fecha_hora_peru_str()
                    cambio_guardado = True

        # 7. ALERTA DEFENSIVA: STOP LOSS INICIAL (-8%)
        if precio_actual <= precio_sl_inicial and clave_sl not in estado_ventas and clave_t1 not in estado_ventas:
            fecha_hora_alerta = obtener_fecha_hora_peru_str()
            msg = f"""🛑 ⚠️ *ALERTA DEFENSIVA - STOP LOSS ACTIVADO (-{stop_loss_pct:.0f}%)* ⚠️
📅 *Fecha y Hora:* {fecha_hora_alerta} (GMT-5)

🪙 *Activo:* {nombre} ({simbolo}/USDT)
⚙️ *Sector:* Criptomonedas / Portafolio Activo

📊 *ENLACES OFICIALES:*
• 🟡 *Binance Spot (Vender):* {binance_url}
• 📈 *TradingView:* {tradingview_url}

📝 *Explicación para Carlos:*
Carlos, te recomiendo **cerrar/vender tu posición** en *{nombre} ({simbolo})* para proteger tu capital, ya que tocó tu nivel de corte defensivo inicial en {formatear_precio(precio_actual)} USDT ({ganancia_pct:.2f}%). Ejecutar el Stop Loss evita caídas mayores y salva el 92% de tu dinero intacto.

🎯 *Niveles de Control:*
• *Precio de Compra:* {formatear_precio(precio_compra)} USDT
• *Precio de Salida:* {formatear_precio(precio_actual)} USDT
• *Nivel Stop Loss:* {formatear_precio(precio_sl_inicial)} USDT

_Sistema Predictivo Multisectorial - Web3 Crypto_"""
            
            print(f"\n[STOP LOSS ACTIVADO]\n{msg}\n")
            if notificar_telegram:
                try:
                    enviar_alerta_telegram(msg)
                except Exception as e_sl:
                    print(f"❌ Error al enviar alerta Telegram Stop Loss: {e_sl}")
            estado_ventas[clave_sl] = obtener_fecha_hora_peru_str()
            cambio_guardado = True
            
    if cambio_guardado:
        estado["portafolio_ventas"] = estado_ventas
        guardar_estado(estado)

# ======================================================================================
# GENERADOR DE REPORTE EXCEL GERENCIAL / PRESENTACIÓN DE DIRECTORIO
# ======================================================================================

def guardar_reporte_excel_seguro(wb, nombre_archivo):
    """
    Guarda el libro Excel de forma inteligente:
    - En PC Local (Windows): Guarda exclusivamente en el Escritorio (Desktop o OneDrive/Desktop).
    - En Servidores Cloud (GitHub Actions / Linux): Guarda en la carpeta del proyecto sin errores.
    - Protegido contra bloqueos si el archivo ya está abierto en Excel.
    """
    home = os.path.expanduser("~")
    posibles_escritorios = [
        os.path.join(home, "Desktop"),
        os.path.join(home, "OneDrive", "Desktop"),
        os.path.join(home, "Escritorio"),
        os.path.join(home, "OneDrive", "Escritorio")
    ]
    
    ruta_destino = None
    es_escritorio = False
    
    # Si NO estamos en GitHub Actions, buscar el Escritorio local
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
            print(f"\n📊 [EXCEL GERENCIAL GENERADO EN ESCRITORIO]\n📁 Ruta: {ruta_destino}")
        else:
            print(f"\n📊 [REPORTE EXCEL PROCESADO CON ÉXITO]\n📁 Ruta: {ruta_destino}")
        return ruta_destino
    except PermissionError:
        base_dir = os.path.dirname(ruta_destino) if ruta_destino else DIRECTORIO_BASE
        ruta_alt = os.path.join(base_dir, f"Copia_{nombre_archivo}")
        try:
            wb.save(ruta_alt)
            print(f"\n⚠️ [AVISO] El Excel principal estaba abierto. Se guardó copia en: {ruta_alt}")
            return ruta_alt
        except Exception:
            return None
    except Exception as e:
        print(f"\n⚠️ [AVISO] No se pudo guardar el reporte Excel: {e}")
        return None

def exportar_reporte_excel_gerencial(resultados, estado=None, fng=None):
    """
    Genera un archivo Excel con presentación ejecutiva simplificada y ultra-práctica.
    Incluye semáforo de decisión visual, comentarios flotantes de sector y se guarda
    exclusivamente en el Escritorio de Carlos.
    """
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        from openpyxl.comments import Comment
    except ImportError:
        print("[AVISO] openpyxl no está instalado. No se pudo generar el reporte Excel.")
        return None

    if not resultados:
        return None

    wb = openpyxl.Workbook()
    
    # -------------------------------------------------------------
    # HOJA 0: GUÍA EJECUTIVA Y LEYENDA DE CAMPOS (PRIMERA PESTAÑA)
    # -------------------------------------------------------------
    ws0 = wb.active
    ws0.title = "📖 Leyenda"
    ws0.views.sheetView[0].showGridLines = True

    # Estilos Base
    font_title = Font(name="Segoe UI", size=13, bold=True, color="FFFFFF")
    font_sec_hdr = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    font_card_hdr = Font(name="Segoe UI", size=8.5, bold=True, color="FFFFFF")
    font_tbl_hdr = Font(name="Segoe UI", size=9.5, bold=True, color="FFFFFF")
    font_data = Font(name="Segoe UI", size=9, color="0F172A")
    font_data_bold = Font(name="Segoe UI", size=9, bold=True, color="0F172A")
    font_link = Font(name="Segoe UI", size=8.5, color="2563EB", underline="single")

    fill_navy = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")     # Slate 900
    fill_slate = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")    # Slate 800
    fill_section = PatternFill(start_color="334155", end_color="334155", fill_type="solid")  # Slate 700
    fill_card_bg = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid") # Slate 50
    fill_zebra_1 = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
    fill_zebra_2 = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    fill_buy_purple = PatternFill(start_color="F3E8FF", end_color="F3E8FF", fill_type="solid")  # Purple 100 / Lila
    font_buy_purple = Font(name="Segoe UI", size=9.5, bold=True, color="6B21A8")                # Purple 700 / Morado
    fill_purple_hdr = PatternFill(start_color="6D28D9", end_color="6D28D9", fill_type="solid") # Purple 700

    fill_buy_cyan = PatternFill(start_color="CFFAFE", end_color="CFFAFE", fill_type="solid")  # Cyan 100 / Light Cyan
    font_buy_cyan = Font(name="Segoe UI", size=9.5, bold=True, color="0891B2")                # Cyan 600 / Dark Cyan
    fill_cyan_hdr = PatternFill(start_color="0891B2", end_color="0891B2", fill_type="solid")   # Cyan 600

    fill_buy_green = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")  # Emerald 100
    font_buy_green = Font(name="Segoe UI", size=9.5, bold=True, color="166534")

    fill_wait_amber = PatternFill(start_color="FEF9C3", end_color="FEF9C3", fill_type="solid") # Amber 100
    font_wait_amber = Font(name="Segoe UI", size=9.5, bold=True, color="854D0E")

    fill_no_red = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")      # Red 100
    font_no_red = Font(name="Segoe UI", size=9.5, bold=True, color="991B1B")

    # Resaltado visual solicitado por Carlos: Amarillo + Texto Rojo para todo lo ADICIONAL del MIX Trader Pro
    fill_mix_new = PatternFill(start_color="FFF59D", end_color="FFF59D", fill_type="solid")     # Yellow 200 (Sombreado Amarillo)
    font_mix_new = Font(name="Segoe UI", size=9, bold=True, color="B91C1C")                     # Red 700 (Texto Rojo Negrita)
    font_mix_hdr = Font(name="Segoe UI", size=9.5, bold=True, color="B91C1C")                   # Red 700 para cabeceras nuevas MIX

    thin_border_side = Side(border_style="thin", color="E2E8F0")
    thin_border = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

    # 1. Banner Principal de Leyenda (Lado Izquierdo)
    ws0.merge_cells("A1:D1")
    cell_l_title = ws0["A1"]
    cell_l_title.value = "📖 GUÍA EJECUTIVA — 5 PILARES WEB3 + TRADER PROFESIONAL (RADAR DINÁMICO CRIPTO)"
    cell_l_title.font = font_title
    cell_l_title.fill = fill_navy
    cell_l_title.alignment = Alignment(horizontal="center", vertical="center")
    ws0.row_dimensions[1].height = 34

    # Subtítulo explicativo
    ws0.merge_cells("A2:D2")
    c_sub = ws0["A2"]
    c_sub.value = "Blanco = Base Web3 anterior | 🟡 Amarillo + Rojo = Adiciones Trader Profesional + Radar Dinámico Binance Spot & DeFiLlama."
    c_sub.font = Font(name="Segoe UI", size=9.5, italic=True, color="475569")
    c_sub.alignment = Alignment(horizontal="center", vertical="center")
    ws0.row_dimensions[2].height = 22

    # Configuración de anchos de columna en Leyenda (A-D Izquierda, E Separador, F-Q Widescreen Derecha)
    ws0.column_dimensions["A"].width = 28
    ws0.column_dimensions["B"].width = 22
    ws0.column_dimensions["C"].width = 46
    ws0.column_dimensions["D"].width = 62
    ws0.column_dimensions["E"].width = 3

    for col_c in ["F", "G", "H", "I", "J", "K", "L", "M", "N", "O", "P", "Q"]:
        ws0.column_dimensions[col_c].width = 8.43

    # Encabezados de la tabla de Leyenda (Fila 4 - Izquierda)
    l_headers = [
        ("Campo / Métrica", Alignment(horizontal="left", vertical="center")),
        ("Ubicación / Módulo", Alignment(horizontal="center", vertical="center")),
        ("Significado y Definición Ejecutiva", Alignment(horizontal="left", vertical="center")),
        ("Interpretación Práctica y Regla Operativa", Alignment(horizontal="left", vertical="center"))
    ]
    ws0.row_dimensions[4].height = 26
    for col_idx, (h_text, align) in enumerate(l_headers, 1):
        c = ws0.cell(row=4, column=col_idx)
        c.value = h_text
        c.font = font_tbl_hdr
        c.fill = fill_slate
        c.alignment = align
        c.border = thin_border

    # Datos de la Leyenda estructurados por secciones
    items_leyenda = [
        # --- SECCIÓN 1: CABECERA Y METADATOS KPI ---
        ("SECCIÓN: 1. TARJETAS KPI DE MERCADO Y METADATOS", "", "", "", "HEADER"),
        ("🕒 FECHA Y HORA DE CONSULTA", "Cabecera KPI", "Momento exacto en el que el bot consultó los precios y calculó los indicadores.", "Garantiza la vigencia temporal del reporte y la frescura de las cotizaciones en tiempo real.", "ROW"),
        ("📊 SENTIMIENTO DE MERCADO", "Cabecera KPI", "Índice Fear & Greed (Miedo y Codicia) de 0 a 100 del ecosistema cripto global.", "<25: Miedo Extremo (oportunidad por pánico); 25-45: Miedo; 46-55: Neutral; 56-75: Codicia; >75: Codicia Extrema (precaución).", "ROW"),
        ("🌐 UNIVERSO MONITOREADO", "Cabecera KPI", "Total de criptomonedas y protocolos Web3 analizados en tiempo real por el sistema.", "Al pasar el cursor sobre los símbolos en la tabla se despliegan comentarios con el Sector Web3 y Catalizador.", "ROW"),
        ("💎 OPORTUNIDADES COMPRA", "Cabecera KPI", "Conteo de activos que cumplen simultáneamente todas las condiciones cuantitativas (Score ≥ 75).", "Indica cuántos activos están listos para compra táctica inmediata (desglosando Infinitas 🔮 y Exponenciales 💎).", "ROW"),

        # --- SECCIÓN 2: LOS 5 PILARES WEB3 + TRADER PROFESIONAL (MIX COMPLETO: ENTREGA 1 + ENTREGA 2) ---
        ("SECCIÓN: 2. LOS 5 PILARES WEB3 + TRADER PROFESIONAL (🟡 AMARILLO / ROJO = ADICIONAL NUEVO)", "", "", "", "HEADER"),
        ("📌 NOTA VISUAL (ANTES vs NUEVO MIX)", "Guía Rápida", "Filas blancas/grises = Base 5 Pilares Web3 que ya tenías. Filas SOMBREADAS EN AMARILLO CON TEXTO ROJO = Capa adicional de Traders Profesionales mejor rankeados + Radar Dinámico Binance Spot & DeFiLlama (siempre 5 Pilares, nunca 10).", "Te permite distinguir de inmediato qué era lo anterior Web3 y todo lo nuevo agregado por Trader Profesional y Radar Dinámico.", "ROW_NEW"),
        ("🏛️ Pilar 1 (Base Web3): Sector Web3 — 0 Memecoins", "5 Pilares Web3 (1/5)", "9 sectores con utilidad real (IA/DePIN, RWA, Capas 1/2, DeFi, Oráculos, Staking, Pagos, Interop.).", "Peso explícito por sector y VETO ABSOLUTO a 49 memecoins + categoría Meme de DeFiLlama (Score 0).", "ROW"),
        ("🆕 [+ TRADER PRO & RADAR DINÁMICO — Pilar 1]: Escáner Todo Binance Spot + DeFiLlama TVL/Ingresos", "NUEVO MIX (1/5)", "Escanea dinámicamente TODOS los pares USDT de Binance Spot fuera de los 33 base (liquidez ≥ $5M, sin stablecoins ni memecoins) y los cruza en vivo con DeFiLlama (TVL ≥ $15M o Ingresos/Fees 24h ≥ $10K, hasta Top 12 quirúrgicos).", "Cualquier cripto nueva con tracción real pasa los mismos 5 Pilares Web3 + Trader Profesional. Si supera TVL ≥ $100M o Fees 24h ≥ $50K recibe +2 pts de convicción on-chain.", "ROW_NEW"),
        ("📉 Pilar 2 (Base Web3): Descuento Técnico RSI-14 Real", "5 Pilares Web3 (2/5)", "RSI-14 calculado sobre velas diarias 1D reales (60d) en zona de acumulación barata (<48) o sobreventa (<35).", "Compuerta anti-sobrecompra: RSI ≤ 62 para Infinita y RSI ≤ 66 para Exponencial. Prohíbe comprar en techos.", "ROW"),
        ("🆕 [+ TRADER PRO — Pilar 2]: Confirmación de Piso / Giro", "NUEVO MIX (2/5)", "Verifica señal real de frenado en la vela diaria (cierre ≥ apertura, mecha inferior de absorción ≥ 45%, mínimo defendido o giro alcista de RSI-14 vs día previo).", "BLOQUEA 'cuchillos cayendo' (-6 pts y estado MONITOREO si cae ≥4% sin absorción). Si confirma piso con RSI ≤ 50 suma +2 pts.", "ROW_NEW"),
        ("📈 Pilar 3 (Base Web3): Tendencia SMA20 / SMA50", "5 Pilares Web3 (3/5)", "Validación de tendencia y soporte real sobre SMA20 y SMA50 con velas 1D.", "Confirma giro o continuación alcista sobre soportes móviles institucionales.", "ROW"),
        ("🆕 [+ TRADER PRO — Pilar 3]: Régimen BTC + Fuerza ALT/BTC", "NUEVO MIX (3/5)", "Evalúa en vivo si BTC está ALCISTA, NEUTRAL o DEFENSIVO (BTC < SMA50 en caída) y calcula la Fuerza Relativa 7d de cada altcoin frente a BTC (ALT/BTC 7d).", "Si BTC está DEFENSIVO penaliza -5 pts y sube el umbral (+3 pts: Infinita ≥ 91, Exponencial ≥ 88). Premia +3 pts a monedas con ALT/BTC ≥ +3% y penaliza -3 pts si ≤ -5%.", "ROW_NEW"),
        ("📊 Pilar 4 (Base Web3): Liquidez y Volumen Spot ≥ $5M", "5 Pilares Web3 (4/5)", "Volumen 24h en Binance Spot ≥ $5M USD y Ratio de volumen rodante 24h vs promedio 10 días cerrados (≥ 1.05x).", "Valida interés institucional real y evita trampas ilíquidas o riesgo de deslistado.", "ROW"),
        ("🆕 [+ TRADER PRO — Pilar 4]: Acumulación vs Pánico", "NUEVO MIX (4/5)", "Distingue volumen comprador real en ruptura/soporte (ACUMULACIÓN: Vol ≥ 1.25x con precio al alza o piso firme) frente a volumen de liquidación (PÁNICO_VENTA: Vol ≥ 1.30x en caída ≥ -3% sin piso).", "Si detecta PÁNICO_VENTA penaliza -6 pts y bloquea la señal de compra hasta que cese la distribución.", "ROW_NEW"),
        ("💎 Pilar 5 (Base Web3): Techo Real de Market Cap", "5 Pilares Web3 (5/5)", "Validación en vivo (CoinGecko Top 500) del Market Cap real para delimitar el multiplicador máximo.", "$30M–$300M USD + Vol ≥ $5M = Gema Asimétrica (Infinita 10X-50X+); ≥ $300M USD = Large/Mid Cap (máx. Exponencial 2X-4X, ej. ADA/BTC/ETH/SOL).", "ROW"),
        ("🆕 [+ TRADER PRO — Pilar 5]: Ratio MCap / FDV ≥ 45%", "NUEVO MIX (5/5)", "Calcula desde CoinGecko (gratis) qué % del suministro total ya circula (Market Cap ÷ Fully Diluted Valuation).", "Si MCap/FDV < 45% (alta dilución / desbloqueos VC), resta -4 pts y BLOQUEA COMPRA INFINITA para evitar trampas inflacionarias.", "ROW_NEW"),
        ("🆕 [+ TRADER PRO — Escudo SL]: Stop Loss por ATR-14", "NUEVO MIX (SL)", "Reemplaza el -8%/-6% fijo ciego por volatilidad real de 14 días (ATR-14): 1.5× ATR en Large/Mid Caps (tope 4.5%–10%) y 1.75× ATR en Gemas (tope 4.5%–12%).", "Reduce barridos falsos por ruido diario normal. Sigue operando en MODO SEMI-AUTOMÁTICO con Break-Even +15% y Trailing sugerido.", "ROW_NEW"),

        # --- SECCIÓN 3: RADAR MULTISECTORIAL ---
        ("SECCIÓN: 3. TABLA RADAR MULTISECTORIAL (5 PILARES WEB3 + TRADER PROFESIONAL)", "", "", "", "HEADER"),
        ("#", "Radar Multisectorial", "Número correlativo de ranking según la calificación algorítmica.", "Ordena las oportunidades de mayor a menor puntuación técnica y fundamental.", "ROW"),
        ("Símbolo", "Radar Multisectorial", "Ticker oficial de la criptomoneda en Binance (ej. BTC, ETH, SOL, NEAR o gemas dinámicas).", "Contiene una nota flotante con Sector Web3, DeFiLlama TVL/Fees, Pilar 5 (MCap + FDV), Régimen BTC, ALT/BTC y Catalizador.", "ROW"),
        ("Nombre del Activo", "Radar Multisectorial", "Nombre completo del proyecto, protocolo o blockchain analizada.", "Identifica la tecnología o token de utilidad respaldado en el ecosistema cripto.", "ROW"),
        ("🆕 Origen Radar (MIX)", "Radar (NUEVO MIX)", "Indica si el activo pertenece al catálogo base de 33 Web3 o fue descubierto en vivo por el Radar Dinámico de todo Binance Spot + DeFiLlama.", "🚀 Dinámico Spot = nueva oportunidad detectada fuera de los 33 tradicionales que superó el filtro quirúrgico.", "ROW_NEW"),
        ("🆕 TVL / Fees DeFiLlama (MIX)", "Radar (NUEVO MIX)", "Valor Total Bloqueado (TVL) e Ingresos/Comisiones reales de 24h en DeFiLlama (Pilar 1 MIX Entrega 2).", "TVL ≥ $100M o Fees 24h ≥ $50K confirman uso real del protocolo (+2 pts de convicción on-chain).", "ROW_NEW"),
        ("Market Cap (USD)", "Radar Multisectorial", "Capitalización de mercado real en vivo (CoinGecko Top 500) utilizada por el Pilar 5.", "$30M–$300M = Gema apta para Infinita; ≥ $300M = Large/Mid Cap consolidada (máx. Exponencial).", "ROW"),
        ("🆕 MCap / FDV (MIX)", "Radar (NUEVO MIX)", "Porcentaje de suministro circulante frente al valor totalmente diluido (Pilar 5 MIX).", "≥ 45% ✓ = tokenomía apta; < 45% ⚠️ = alta dilución VC (bloquea Compra Infinita).", "ROW_NEW"),
        ("Precio Actual (USDT)", "Radar Multisectorial", "Cotización de mercado en tiempo real en dólares Tether.", "Precio de referencia para evaluar rangos de entrada y distancias a targets y stop loss.", "ROW"),
        ("Score (0-100)", "Radar Multisectorial", "Calificación predictiva integral basada en los 5 Pilares MIX (Web3 + Trader Pro).", "≥88 + Gema $30M–$300M + FDV≥45%: Infinita (Lila); ≥85: Exponencial (Cian); 75-84: Comprar (Verde); 65-74: Acumular (Ámbar); <65: No Comprar (Rojo). Si BTC DEFENSIVO exige +3 pts.", "ROW"),
        ("Diagnóstico Técnico", "Radar Multisectorial", "Estado del oscilador RSI-14 en temporalidad diaria 1D.", "Sobreventa (<35) = Descuento; Acumulación (35-48); Neutral (48-62); Sobrecompra (>72) = Precaución.", "ROW"),
        ("🆕 ALT/BTC 7d (MIX)", "Radar (NUEVO MIX)", "Fuerza relativa de 7 días de la moneda frente a Bitcoin (Pilar 3 MIX).", "Positivo (≥ +3%) = liderazgo real sobre BTC (+3 pts); muy negativo (≤ -5%) = debilidad relativa (-3 pts).", "ROW_NEW"),
        ("🆕 Piso & Vol (MIX)", "Radar (NUEVO MIX)", "Veredicto combinado de Confirmación de Piso (Pilar 2 MIX) y Régimen de Volumen (Pilar 4 MIX).", "✓ Piso | ACUM = entrada institucional limpia; ⚠️ Cuchillo o ⚠️ PÁNICO = compra bloqueada hasta estabilización.", "ROW_NEW"),
        ("Volumen 24h (USDT)", "Radar Multisectorial", "Volumen total en dólares transado durante las últimas 24 horas en Binance.", "Valida el interés institucional (≥ $5M USD) y la liquidez operativa.", "ROW"),
        ("Target 1 (+15%)", "Radar Multisectorial", "Primer precio objetivo calculado con +15% sobre el precio actual.", "Nivel táctico para subir Stop Loss a Break-Even (0% riesgo) en Modo Semi-Auto.", "ROW"),
        ("Target 2 (+35%)", "Radar Multisectorial", "Segundo precio objetivo de rendimiento extendido (+35%).", "Nivel de expansión para escalar el Trailing Stop sugerido a +15%.", "ROW"),
        ("🆕 Stop Loss ATR-14 (MIX)", "Radar (NUEVO MIX)", "Stop Loss sugerido calculado dinámicamente por volatilidad real ATR-14 (4.5%–12%).", "Adaptado al ruido real de cada cripto en Modo Semi-Auto (reemplaza el -8% fijo ciego).", "ROW_NEW"),
        ("Rango Compra Sugerido", "Radar Multisectorial", "Banda de precios óptima recomendada para colocar órdenes limitadas.", "Permite comprar en retrocesos saludables (-3% a +1.5%) evitando comprar en techos de mercado.", "ROW"),
        ("Acción / Semáforo", "Radar Multisectorial", "Veredicto ejecutivo simplificado para toma de decisiones sin ambigüedad.", "🔮 INFINITA (Lila), 💎 EXPONENCIAL (Cian), 🟢 COMPRAR (Verde), 🟡 ACUMULAR (Ámbar), 🔴 NO COMPRAR (Rojo).", "ROW"),
        ("Comprar en Binance", "Radar Multisectorial", "Enlace directo e interactivo al par de trading spot oficial en Binance.", "Abre directamente la interfaz de negociación con el par cripto/USDT.", "ROW"),
        ("Ver TradingView", "Radar Multisectorial", "Enlace directo al gráfico interactivo avanzado con herramientas técnicas.", "Permite revisar velas japonesas, soportes, resistencias y volumen en detalle.", "ROW"),

        # --- SECCIÓN 4: CONTROL DE PORTAFOLIO ACTIVO ---
        ("SECCIÓN: 4. TABLA PORTAFOLIO ACTIVO (CONTROL DE MIS COMPRAS)", "", "", "", "HEADER"),
        ("Ticker / Activo", "Portafolio Activo", "Símbolo y nombre del proyecto adquirido en cartera.", "Identificador de la posición abierta y registrada en mis_compras_crypto.json.", "ROW"),
        ("Fecha Compra", "Portafolio Activo", "Fecha en la que se ejecutó la orden de adquisición del activo.", "Permite evaluar la antigüedad y tiempo de maduración de la posición.", "ROW"),
        ("Precio Compra (USDT)", "Portafolio Activo", "Precio promedio unitario de adquisición de la posición.", "Base matemática para el cálculo de ganancias, targets y niveles de trailing stop.", "ROW"),
        ("Precio Actual (USDT)", "Portafolio Activo", "Cotización de mercado en tiempo real de la criptomoneda.", "Permite valorizar la posición al instante con datos en vivo.", "ROW"),
        ("Cantidad", "Portafolio Activo", "Número total de unidades o tokens en posesión en la cuenta.", "Multiplicador para obtener la inversión total y el valor de liquidación actual.", "ROW"),
        ("Inversión Total (USDT)", "Portafolio Activo", "Capital total desembolsado en la compra (Precio Compra × Cantidad).", "Mide la exposición de capital neta asignada al activo en la cartera.", "ROW"),
        ("Valor Actual (USDT)", "Portafolio Activo", "Valor de mercado presente de la tenencia (Precio Actual × Cantidad).", "Muestra el patrimonio líquido actual si se cerrara la posición en este momento.", "ROW"),
        ("Ganancia / Pérdida ($)", "Portafolio Activo", "Beneficio o pérdida neta no realizada en dólares (Valor Actual - Inversión).", "Fondo Verde si es positivo (Ganancia) o Fondo Rojo si es negativo (Pérdida).", "ROW"),
        ("Rendimiento (%)", "Portafolio Activo", "Retorno porcentual sobre el capital invertido ((P. Actual - P. Compra) / P. Compra).", "Porcentaje de valorización o depreciación acumulada de la posición.", "ROW"),
        ("Target 1 (+15%) al Target 5 (+100%)", "Portafolio Activo", "Metas escalonadas de salida programada (+15%, +35%, +50%, +75%, +100%).", "Permiten ejecutar tomas parciales de ganancias a medida que el precio escala niveles.", "ROW"),
        ("Trailing Stop Sugerido", "Portafolio Activo", "Stop móvil dinámico que sube progresivamente para proteger ganancias acumuladas.", "Sube automáticamente: Inicial -8% → Break-even 0% (al tocar T1) → +15% (al tocar T2) → +35% (al tocar T3) → +50% (al tocar T4) → +75% (al tocar T5).", "ROW"),

        # --- SECCIÓN 5: MATRIZ DE DECISIÓN Y REGLAS DE ORO ---
        ("SECCIÓN: 5. MATRIZ DE DECISIÓN DEL SEMÁFORO Y GESTIÓN DE RIESGO", "", "", "", "HEADER"),
        ("🔮 COMPRA INFINITA (Score ≥ 88)", "Matriz de Decisión", "Cumple los 5 Pilares en Gema Web3 ($30M–$300M M.Cap, Vol ≥ $5M, RSI ≤ 62, 0 Memecoins).", "Potencial Asimétrico Abierto (10X–50X+). Trailing Stop Infinito sugerido (Modo Semi-Auto). Estilo LILA.", "ROW"),
        ("💎 COMPRA EXPONENCIAL (Score ≥ 85)", "Matriz de Decisión", "Cumple los 5 Pilares en Large/Mid Caps consolidadas (≥ $300M M.Cap, ej. ADA/BTC/ETH/SOL, RSI ≤ 66).", "Máxima prioridad institucional. Multi-Targets seguros hasta +100% (2X). Estilo CIAN.", "ROW"),
        ("🟢 COMPRAR (Score 75-84)", "Matriz de Decisión", "Activo en zona óptima de alta probabilidad alcista.", "Ejecutar compra dentro del rango sugerido. Configurar Stop Loss defensivo.", "ROW"),
        ("🟡 ACUMULAR (Score 65-74)", "Matriz de Decisión", "Activo de calidad en fase de consolidación o acumulación.", "Compras fraccionadas (DCA) o esperar gatillo técnico para entrar con posición completa.", "ROW"),
        ("🔴 NO COMPRAR (Score < 65)", "Matriz de Decisión", "Activo sin confluencia técnica favorable, sobrecompra o tendencia bajista.", "Mantenerse al margen; preservar liquidez para oportunidades con Score ≥ 75.", "ROW"),
        ("🛡️ REGLA DE ORO DEL TRAILING STOP (SEMI-AUTO)", "Gestión de Riesgo", "Mecanismo para asegurar que una ganancia jamás se convierta en pérdida.", "Al alcanzar Target 1 (+15%), BOTCDA sugiere subir el Stop Loss al precio de entrada (Break-Even 0%) para confirmarlo en Binance, y luego escalar +15%, +35%, +50% y +75%.", "ROW")
    ]

    l_row = 5
    for item in items_leyenda:
        if item[4] == "HEADER":
            ws0.row_dimensions[l_row].height = 24
            ws0.merge_cells(start_row=l_row, start_column=1, end_row=l_row, end_column=4)
            h_cell = ws0.cell(row=l_row, column=1)
            h_cell.value = item[0]
            h_cell.font = font_sec_hdr
            h_cell.fill = fill_section
            h_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
            for c_idx in range(1, 5):
                ws0.cell(row=l_row, column=c_idx).border = thin_border
        else:
            es_nuevo_mix = (item[4] == "ROW_NEW")
            ws0.row_dimensions[l_row].height = 30 if es_nuevo_mix else 24
            bg_f = fill_mix_new if es_nuevo_mix else (fill_zebra_1 if (l_row % 2 == 1) else fill_zebra_2)
            fnt_primary = font_mix_new if es_nuevo_mix else font_data_bold
            fnt_body = font_mix_new if es_nuevo_mix else font_data
            campo, modulo, desc, regla = item[0], item[1], item[2], item[3]
            
            c1 = ws0.cell(row=l_row, column=1, value=campo)
            c1.font = fnt_primary
            c1.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            
            c2 = ws0.cell(row=l_row, column=2, value=modulo)
            c2.font = fnt_primary if es_nuevo_mix else font_data
            c2.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            
            c3 = ws0.cell(row=l_row, column=3, value=desc)
            c3.font = fnt_body
            c3.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            
            c4 = ws0.cell(row=l_row, column=4, value=regla)
            c4.font = fnt_body
            c4.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

            for cell_item in [c1, c2, c3, c4]:
                cell_item.fill = bg_f
                cell_item.border = thin_border
        l_row += 1

    # -------------------------------------------------------------
    # BLOQUE LATERAL DERECHO EN LEYENDA (COLUMNAS F A Q - WIDESCREEN)
    # -------------------------------------------------------------
    # Banner Superior Comparativo (Filas 1 y 2)
    ws0.merge_cells("F1:Q1")
    c_side_t = ws0["F1"]
    c_side_t.value = "💎 COMPRA EXPONENCIAL (CIAN) VS 🔮 COMPRA INFINITA (LILA / MORADO)"
    c_side_t.font = font_title
    c_side_t.fill = fill_navy
    c_side_t.alignment = Alignment(horizontal="center", vertical="center")

    ws0.merge_cells("F2:Q2")
    c_side_s = ws0["F2"]
    c_side_s.value = "Cuadro comparativo maestro de Tokenomía, 5 Pilares y Protocolo de Retiro Seguro para Widescreen."
    c_side_s.font = Font(name="Segoe UI", size=9.5, italic=True, color="475569")
    c_side_s.alignment = Alignment(horizontal="center", vertical="center")

    # Encabezado Sección Comparativa (Fila 4)
    ws0.merge_cells("F4:Q4")
    c_comp_hdr = ws0["F4"]
    c_comp_hdr.value = "⚖️ MATRIZ COMPARATIVA MAESTRA: EXPONENCIAL (CIAN) VS INFINITA (LILA)"
    c_comp_hdr.font = font_sec_hdr
    c_comp_hdr.fill = fill_section
    c_comp_hdr.alignment = Alignment(horizontal="center", vertical="center")

    # Encabezados Columnas (Fila 5)
    ws0.merge_cells("F5:K5")
    c_exp_h = ws0["F5"]
    c_exp_h.value = "💎 COMPRA EXPONENCIAL (CIAN)"
    c_exp_h.font = Font(name="Segoe UI", size=9.5, bold=True, color="FFFFFF")
    c_exp_h.fill = fill_cyan_hdr
    c_exp_h.alignment = Alignment(horizontal="center", vertical="center")

    ws0.merge_cells("L5:Q5")
    c_inf_h = ws0["L5"]
    c_inf_h.value = "🔮 COMPRA INFINITA (LILA / MORADO)"
    c_inf_h.font = Font(name="Segoe UI", size=9.5, bold=True, color="FFFFFF")
    c_inf_h.fill = fill_purple_hdr
    c_inf_h.alignment = Alignment(horizontal="center", vertical="center")

    matriz_comparativa_completa = [
        # --- BLOQUE 1: PERFIL, TOKENOMÍA Y POTENCIAL ---
        ("SECCION", "📊 BLOQUE 1: PERFIL, TOKENOMÍA Y POTENCIAL", "📊 BLOQUE 1: PERFIL, TOKENOMÍA Y POTENCIAL"),
        ("DATA", "🏛️ Large/Mid Caps Consolidadas (BTC, ETH, SOL, ADA, BNB)", "🚀 Gemas Web3 Baja Capitalización (OP, GRT, LDO, PENDLE, FET)", font_data_bold, font_data_bold, fill_zebra_1),
        ("DATA", "M.Cap ≥ $300M USD (CoinGecko en vivo) | Alta Liquidez", "M.Cap $30M–$300M USD + Vol ≥ $5M | Asimetría Abierta", font_data, font_data, fill_zebra_2),
        ("DATA", "+15% a +100% (2X) | Techo Ciclo: +200% a +400%", "+500% a +10,000%+ (Sin techo matemático fijo)", font_buy_cyan, font_buy_purple, fill_zebra_1),
        ("DATA", "Mecánica: Trailing Stop por Targets (T1 a T5)", "Mecánica: Trailing Stop Infinito (+1,000%+)", font_data, font_data, fill_zebra_2),
        ("DATA", "Máxima Liquidez Spot Inmediata en Binance", "Alta Asimetría | Salida Progresiva / Escalonada", font_data, font_data, fill_zebra_1),
        ("DATA", "Riesgo Mínimo Institucional (Cero quiebre)", "Volatilidad Alta | Retorno Asimétrico 10X a 100X", font_data, font_data, fill_zebra_2),

        # --- BLOQUE 2: CUMPLIMIENTO DE LOS 5 PILARES MAESTROS ---
        ("SECCION", "🏛️ BLOQUE 2: LOS 5 PILARES EN EXPONENCIAL", "🏛️ BLOQUE 2: LOS 5 PILARES EN INFINITA"),
        ("DATA", "Pilar 1: Capa 1 / Ecosistema con TVL Masivo", "Pilar 1: Protocolo de IA / RWA de Alta Innovación", font_data, font_data, fill_zebra_1),
        ("DATA", "Pilar 2: RSI 48-62 en Expansión o Sobreventa (<35)", "Pilar 2: RSI en Suelo de Acumulación Barata (<48)", font_data, font_data, fill_zebra_2),
        ("DATA", "Pilar 3: Soporte Institucional (Precio > SMA20/50)", "Pilar 3: Giro Alcista Temprano sobre Medias SMA", font_data, font_data, fill_zebra_1),
        ("DATA", "Pilar 4: Inyección Institucional (+30% vs promedio)", "Pilar 4: Explosión de Volumen Comprador (+50% a +100%)", font_data, font_data, fill_zebra_2),
        ("DATA", "Pilar 5: Multiplicador delimitado por liquidez (2X-4X)", "Pilar 5: Emisión Reducida / Potencial Abierto (10X-100X+)", font_data_bold, font_data_bold, fill_zebra_1),

        # --- BLOQUE 3: SALIDA, MONETIZACIÓN Y RETIRO BANCARIO ---
        ("SECCION", "🛡️ BLOQUE 3: GESTIÓN Y RETIRO EXPONENCIAL", "🛡️ BLOQUE 3: GESTIÓN Y RETIRO INFINITO"),
        ("DATA", "Salida: Trailing Stop Dinámico (Escalón T1 a T5)", "Salida: Trailing Stop Dinámico Infinito (Sin tope)", font_data, font_data, fill_zebra_1),
        ("DATA", "Blindaje: Al tocar T1 (+15%), Stop a Break-Even (0%)", "Blindaje: Al tocar T1 (+15%), Stop a Break-Even (0%)", font_data, font_data, fill_zebra_2),
        ("DATA", "Monetización: Venta a USDT en metas fijas", "Monetización: Venta a USDT cuando Trailing Stop corte", font_data, font_data, fill_zebra_1),
        ("DATA", "Retiro Banco: Retiro Binance P2P directo a Banco", "Retiro Banco: Retiro P2P Fraccionado ($1,500 - $2,500 USD)", font_data, font_data, fill_zebra_2),
        ("DATA", "Sustento Legal: Reporte PDF Oficial Órdenes Spot", "Sustento Legal: Reporte PDF Spot + Constancias P2P", font_data, font_data, fill_zebra_1)
    ]

    for offset_idx, item_m in enumerate(matriz_comparativa_completa, start=6):
        tipo_m = item_m[0]
        ws0.row_dimensions[offset_idx].height = 22 if tipo_m == "SECCION" else 20
        
        ws0.merge_cells(start_row=offset_idx, start_column=6, end_row=offset_idx, end_column=11)
        ce = ws0.cell(row=offset_idx, column=6, value=item_m[1])
        
        ws0.merge_cells(start_row=offset_idx, start_column=12, end_row=offset_idx, end_column=17)
        ci = ws0.cell(row=offset_idx, column=12, value=item_m[2])

        if tipo_m == "SECCION":
            ce.font = font_sec_hdr
            ce.fill = fill_slate
            ce.alignment = Alignment(horizontal="center", vertical="center")
            ci.font = font_sec_hdr
            ci.fill = fill_slate
            ci.alignment = Alignment(horizontal="center", vertical="center")
            for col_idx in range(6, 18):
                ws0.cell(row=offset_idx, column=col_idx).fill = fill_slate
                ws0.cell(row=offset_idx, column=col_idx).border = thin_border
        else:
            fnt_exp, fnt_inf, fill_row = item_m[3], item_m[4], item_m[5]
            ce.font = fnt_exp
            ce.alignment = Alignment(horizontal="center", vertical="center")
            ci.font = fnt_inf
            ci.alignment = Alignment(horizontal="center", vertical="center")
            for col_idx in range(6, 18):
                ws0.cell(row=offset_idx, column=col_idx).fill = fill_row
                ws0.cell(row=offset_idx, column=col_idx).border = thin_border

    # Aplicar bordes a banners F1:Q1, F2:Q2, F4:Q4, F5:Q5
    for r_hdr_idx in [1, 2, 4, 5]:
        for col_idx in range(6, 18):
            ws0.cell(row=r_hdr_idx, column=col_idx).border = thin_border

    # -------------------------------------------------------------
    # HOJA 1: RADAR MULTISECTORIAL (PRÁCTICO Y DIRECTO AL GRANO)
    # -------------------------------------------------------------
    ws1 = wb.create_sheet(title="📊 Radar Multisectorial")
    ws1.views.sheetView[0].showGridLines = True

    # 1. BANNER DE TÍTULO (20 Columnas con 6 columnas adicionales Trader Pro + Radar Dinámico resaltadas en amarillo/rojo)
    ws1.merge_cells("A1:T1")
    cell_title = ws1["A1"]
    cell_title.value = "🏛️ SISTEMA PREDICTIVO CRIPTO — 5 PILARES WEB3 + TRADER PROFESIONAL (RADAR DINÁMICO BINANCE + DEFILLAMA)"
    cell_title.font = font_title
    cell_title.fill = fill_navy
    cell_title.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[1].height = 34

    # 2. TARJETAS KPI DE METADATOS (Filas 3 a 5)
    ahora_str = obtener_fecha_hora_peru_str()
    fng_valor = fng.get('valor', 50) if fng else 50
    fng_clase = fng.get('clasificacion', 'Neutral') if fng else 'Neutral'
    reg_btc_kpi = resultados[0].get('regimen_btc', 'NEUTRAL') if resultados else 'NEUTRAL'
    dinamicos_count = len([r for r in resultados if r.get('es_radar_dinamico')])
    base_count = len(resultados) - dinamicos_count
    infinitas_count = len([r for r in resultados if r.get('es_infinita')])
    exponenciales_count = len([r for r in resultados if r.get('es_exponencial')])
    comprar_count = len([r for r in resultados if r.get('score', 0) >= 75 and not r.get('bloqueado_cuchillo_o_panico')])

    if infinitas_count > 0:
        kpi_compras_str = f"{comprar_count} Listos ({exponenciales_count} Exp 💎, {infinitas_count} Inf 🔮)"
        kpi_color = "6D28D9"
    elif exponenciales_count > 0:
        kpi_compras_str = f"{comprar_count} Listos ({exponenciales_count} Exponenciales 💎)"
        kpi_color = "0891B2"
    else:
        kpi_compras_str = f"{comprar_count} Listos para Compra"
        kpi_color = "166534"

    universo_kpi_str = (
        f"{len(resultados)} Criptos ({base_count} Web3 + {dinamicos_count} Radar Dinámico • 0 Memes)"
        if dinamicos_count > 0
        else f"{len(resultados)} Criptos (9 Sectores Web3 • 0 Memecoins)"
    )

    cards = [
        ("A3:D3", "A4:D5", "🕒 FECHA Y HORA DE CONSULTA", f"{ahora_str} (GMT-5)", "0F172A"),
        ("F3:I3", "F4:I5", "📊 SENTIMIENTO & RÉGIMEN BTC (MIX)", f"F&G: {fng_valor}/100 ({fng_clase}) | BTC: {reg_btc_kpi}", "059669" if reg_btc_kpi == "ALCISTA" else ("DC2626" if reg_btc_kpi == "DEFENSIVO" else "0F172A")),
        ("K3:O3", "K4:O5", "🌐 UNIVERSO 5 PILARES WEB3 + TRADER PRO", universo_kpi_str, "2563EB"),
        ("Q3:T3", "Q4:T5", "💎 OPORTUNIDADES COMPRA", kpi_compras_str, kpi_color)
    ]

    for h_range, v_range, h_text, v_text, v_color in cards:
        ws1.merge_cells(h_range)
        h_cell = ws1[h_range.split(":")[0]]
        h_cell.value = h_text
        h_cell.font = font_card_hdr
        h_cell.fill = fill_slate
        h_cell.alignment = Alignment(horizontal="center", vertical="center")

        ws1.merge_cells(v_range)
        v_cell = ws1[v_range.split(":")[0]]
        v_cell.value = v_text
        v_cell.font = Font(name="Segoe UI", size=9.5, bold=True, color=v_color)
        v_cell.fill = fill_card_bg
        v_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws1.row_dimensions[3].height = 18
    ws1.row_dimensions[4].height = 18
    ws1.row_dimensions[5].height = 18

    # 3. ENCABEZADOS DE LA TABLA MAESTRA (Fila 7 - 20 Columnas; las 6 nuevas Trader Pro + Radar Dinámico en amarillo + rojo)
    headers = [
        ("#", 6, False),
        ("Símbolo", 10, False),
        ("Nombre del Activo", 20, False),
        ("🆕 Origen Radar (MIX)", 16, True),
        ("🆕 TVL / Fees DeFiLlama", 21, True),
        ("Market Cap (USD)", 15, False),
        ("🆕 MCap/FDV (MIX)", 14, True),
        ("Precio Actual (USDT)", 16, False),
        ("Score MIX (0-100)", 13, False),
        ("Diagnóstico RSI-14", 26, False),
        ("🆕 ALT/BTC 7d (MIX)", 14, True),
        ("🆕 Piso & Vol (MIX)", 18, True),
        ("Volumen 24h (USDT)", 18, False),
        ("Target 1 (+15%)", 15, False),
        ("Target 2 (+35%)", 15, False),
        ("🆕 SL ATR-14 (MIX)", 18, True),
        ("Rango Compra Sugerido", 22, False),
        ("Acción / Semáforo", 24, False),
        ("Comprar en Binance", 18, False),
        ("Ver TradingView", 18, False)
    ]

    ws1.row_dimensions[7].height = 30
    for col_idx, (h_name, col_w, is_mix_col) in enumerate(headers, 1):
        cell = ws1.cell(row=7, column=col_idx)
        cell.value = h_name
        cell.font = font_mix_hdr if is_mix_col else font_tbl_hdr
        cell.fill = fill_mix_new if is_mix_col else fill_slate
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border
        col_letter = get_column_letter(col_idx)
        ws1.column_dimensions[col_letter].width = col_w

    # 4. FILAS DE DATOS (Fila 8 en adelante)
    row_num = 8
    for idx, r in enumerate(resultados, 1):
        ws1.row_dimensions[row_num].height = 22
        bg_fill = fill_zebra_1 if idx % 2 == 1 else fill_zebra_2

        precio = float(r.get('precio_actual', 0.0))
        score = int(r.get('score', 50))
        es_inf = bool(r.get('es_infinita', False))
        es_exp = bool(r.get('es_exponencial', False))
        bloqueado_mix = bool(r.get('bloqueado_cuchillo_o_panico', False))
        market_cap = float(r.get('market_cap', 0.0))
        mcap_fdv = float(r.get('mcap_fdv_ratio', 0.70))
        fdv_sano = bool(r.get('fdv_sano', True))
        tvl_row = float(r.get('tvl_usd', 0.0) or 0.0)
        fees24_row = float(r.get('fees_24h_usd', 0.0) or 0.0)
        fees30_row = float(r.get('fees_30d_usd', 0.0) or 0.0)
        es_din_row = bool(r.get('es_radar_dinamico', False))
        traccion_dl_row = bool(r.get('traccion_defillama_ok', False))
        rs_btc = float(r.get('fuerza_relativa_btc', 0.0))
        reg_btc_row = str(r.get('regimen_btc', 'NEUTRAL'))
        piso_ok = bool(r.get('piso_confirmado', True))
        cuchillo = bool(r.get('es_cuchillo_cayendo', False))
        vol_reg = str(r.get('regimen_volumen', 'NORMAL'))
        volumen_24h = float(r.get('volumen_24h_usdt', 0.0))
        t1 = float(r.get('target_1', precio * 1.15))
        t2 = float(r.get('target_2', precio * 1.35))
        sl = float(r.get('stop_loss', precio * 0.94))
        sl_pct = float(r.get('stop_loss_pct', 6.0))
        atr_pct = float(r.get('atr_pct', 0.0))
        r_min = float(r.get('rango_compra_min', precio * 0.97))
        r_max = float(r.get('rango_compra_max', precio * 1.015))
        
        simbolo = r.get('simbolo', '')
        nombre = r.get('nombre', simbolo)
        sector = r.get('sector', 'Criptoactivo')
        catalizador = r.get('catalizador', 'Proyecto Web3 con liquidez en Binance.')
        estado_rsi = r.get('estado_rsi', 'Normal')
        binance_url = r.get('binance_url', f"https://www.binance.com/es/trade/{simbolo}_USDT")
        tradingview_url = r.get('tradingview_url', f"https://es.tradingview.com/symbols/{simbolo}USDT/")

        # Formato Market Cap legible y clasificación Pilar 5 MIX
        mcap_lbl = _formatear_usd_corto(market_cap)
        es_gema_row = (UMBRAL_MCAP_MIN_GEMA <= market_cap < UMBRAL_MCAP_MAX_GEMA)
        fdv_lbl = f"{int(round(mcap_fdv * 100))}% {'✓' if fdv_sano else '⚠️'}"
        origen_lbl = "🚀 Dinámico Spot" if es_din_row else "Catálogo Web3"
        if tvl_row > 0 or fees24_row > 0:
            dl_lbl = f"{_formatear_usd_corto(tvl_row)} | {_formatear_usd_corto(fees24_row)}/d"
        else:
            dl_lbl = "N/D"
        tier_pilar5 = (
            f"Gema $30M–$300M | MCap/FDV {fdv_lbl} → {'Apta INFINITA' if fdv_sano else 'Bloqueada Infinita por FDV < 45%'}"
            if es_gema_row
            else f"Large/Mid Cap ≥ $300M | MCap/FDV {fdv_lbl} → Máx. EXPONENCIAL"
        )
        rs_lbl = f"{rs_btc:+.1f}%" if simbolo != 'BTC' else f"BTC ({reg_btc_row})"
        piso_vol_lbl = (
            "⚠️ Cuchillo" if cuchillo
            else ("⚠️ PÁNICO" if vol_reg == "PÁNICO_VENTA"
                  else f"{'✓ Piso' if piso_ok else 'Base'} | {'ACUM' if vol_reg == 'ACUMULACIÓN' else 'Norm'}")
        )
        sl_atr_lbl = f"{formatear_precio(sl)} (-{sl_pct:.1f}%)"

        # Formato numérico adaptativo según valor
        fmt_precio = "$#,##0.00" if precio >= 1.0 else ("$0.0000" if precio >= 0.0001 else "$0.00000000")

        # Semáforo de Acción Ultra-Visible (Sincronizado 100% con Alertas Telegram, KPI y Leyenda)
        if es_inf:
            accion_texto = "🔮 COMPRA INFINITA"
            accion_fill = fill_buy_purple
            accion_font = font_buy_purple
        elif es_exp:
            accion_texto = "💎 COMPRA EXPONENCIAL"
            accion_fill = fill_buy_cyan
            accion_font = font_buy_cyan
        elif bloqueado_mix:
            accion_texto = "🟡 ESPERAR PISO (MIX)"
            accion_fill = fill_wait_amber
            accion_font = font_wait_amber
        elif score >= 75:
            accion_texto = "🟢 COMPRAR"
            accion_fill = fill_buy_green
            accion_font = font_buy_green
        elif score >= 65:
            accion_texto = "🟡 ACUMULAR"
            accion_fill = fill_wait_amber
            accion_font = font_wait_amber
        else:
            accion_texto = "🔴 NO COMPRAR"
            accion_fill = fill_no_red
            accion_font = font_no_red

        valores_fila = [
            (idx, Alignment(horizontal="center"), None, font_data_bold, bg_fill),
            (simbolo, Alignment(horizontal="center"), None, font_mix_new if es_din_row else font_data_bold, fill_mix_new if es_din_row else bg_fill),
            (nombre, Alignment(horizontal="left"), None, font_data, bg_fill),
            (origen_lbl, Alignment(horizontal="center"), None, font_mix_new if es_din_row else font_data_bold, fill_mix_new),
            (dl_lbl, Alignment(horizontal="center"), None, font_buy_green if traccion_dl_row else font_data_bold, fill_mix_new),
            (mcap_lbl, Alignment(horizontal="right"), None, font_buy_purple if es_gema_row else font_data, bg_fill),
            (fdv_lbl, Alignment(horizontal="center"), None, font_mix_new if not fdv_sano else font_buy_green, fill_mix_new),
            (precio, Alignment(horizontal="right"), fmt_precio, font_data_bold, bg_fill),
            (score, Alignment(horizontal="center"), "0", accion_font, accion_fill),
            (estado_rsi, Alignment(horizontal="left"), None, font_data, bg_fill),
            (rs_lbl, Alignment(horizontal="center"), None, font_buy_green if rs_btc >= 3.0 else (font_mix_new if rs_btc <= -5.0 else font_data_bold), fill_mix_new),
            (piso_vol_lbl, Alignment(horizontal="center"), None, font_mix_new if bloqueado_mix else font_data_bold, fill_mix_new),
            (volumen_24h, Alignment(horizontal="right"), "$#,##0", font_data, bg_fill),
            (t1, Alignment(horizontal="right"), fmt_precio, font_data_bold, bg_fill),
            (t2, Alignment(horizontal="right"), fmt_precio, font_data_bold, bg_fill),
            (sl_atr_lbl, Alignment(horizontal="center"), None, font_mix_new, fill_mix_new),
            (f"{formatear_precio(r_min)} - {formatear_precio(r_max)}", Alignment(horizontal="center"), None, font_data, bg_fill),
            (accion_texto, Alignment(horizontal="center"), None, accion_font, accion_fill),
            (f'=HYPERLINK("{binance_url}", "Comprar en Binance")', Alignment(horizontal="center"), None, font_link, bg_fill),
            (f'=HYPERLINK("{tradingview_url}", "Ver en TradingView")', Alignment(horizontal="center"), None, font_link, bg_fill)
        ]

        for col_idx, (val, align, num_fmt, fnt, fill_c) in enumerate(valores_fila, 1):
            c = ws1.cell(row=row_num, column=col_idx)
            c.value = val
            c.alignment = align
            c.font = fnt
            c.fill = fill_c
            c.border = thin_border
            if num_fmt:
                c.number_format = num_fmt

            # Agregar Comentario Flotante con Sector, DeFiLlama, Pilar 5 + MIX y Catalizador en la columna Símbolo (Columna 2)
            if col_idx == 2:
                com = Comment(
                    f"🌐 SECTOR ({origen_lbl}):\n{sector}\n\n"
                    f"🦙 DEFILLAMA ON-CHAIN:\nTVL: {_formatear_usd_corto(tvl_row)} | Fees 24h: {_formatear_usd_corto(fees24_row)} | 30d: {_formatear_usd_corto(fees30_row)}\n\n"
                    f"💎 PILAR 5 MIX ({mcap_lbl}):\n{tier_pilar5}\n\n"
                    f"⚡ 5 PILARES WEB3 + TRADER PRO:\nBTC: {reg_btc_row} | ALT/BTC 7d: {rs_lbl} | {piso_vol_lbl} | ATR-14: {atr_pct:.1f}% (SL -{sl_pct:.1f}%)\n\n"
                    f"💡 CATALIZADOR:\n{catalizador}",
                    "5 Pilares Web3 + Trader Pro"
                )
                com.width = 360
                com.height = 170
                c.comment = com

        row_num += 1

    # Filtros y paneles congelados
    ws1.auto_filter.ref = f"A7:T{row_num-1}"
    ws1.freeze_panes = "A8"

    # -------------------------------------------------------------
    # HOJA 2: PORTAFOLIO ACTIVO (MIS COMPRAS EN BINANCE SPOT)
    # -------------------------------------------------------------
    ws2 = wb.create_sheet(title="💼 Portafolio Activo")
    ws2.views.sheetView[0].showGridLines = True

    ws2.merge_cells("A1:Q1")
    p_title = ws2["A1"]
    p_title.value = "💼 CONTROL GERENCIAL DE PORTAFOLIO ACTIVO - BINANCE SPOT (MULTI-TARGET & TRAILING STOP)"
    p_title.font = font_title
    p_title.fill = fill_navy
    p_title.alignment = Alignment(horizontal="center", vertical="center")
    ws2.row_dimensions[1].height = 34

    p_headers = [
        ("#", 6),
        ("Ticker", 10),
        ("Activo", 20),
        ("Fecha Compra", 14),
        ("Precio Compra (USDT)", 18),
        ("Precio Actual (USDT)", 18),
        ("Cantidad", 14),
        ("Inversión Total (USDT)", 18),
        ("Valor Actual (USDT)", 18),
        ("Ganancia / Pérdida ($)", 18),
        ("Rendimiento (%)", 16),
        ("Target 1 (+15%)", 16),
        ("Target 2 (+35%)", 16),
        ("Target 3 (+50%)", 16),
        ("Target 4 (+75%)", 16),
        ("Target 5 (+100%)", 16),
        ("Trailing Stop Sugerido", 22)
    ]

    ws2.row_dimensions[3].height = 26
    for col_idx, (h_name, col_w) in enumerate(p_headers, 1):
        c = ws2.cell(row=3, column=col_idx)
        c.value = h_name
        c.font = font_tbl_hdr
        c.fill = fill_slate
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = thin_border
        ws2.column_dimensions[get_column_letter(col_idx)].width = col_w

    # Cargar compras activas
    datos_compras = cargar_mis_compras()
    compras_list = datos_compras.get("compras", [])

    p_row = 4
    if compras_list:
        for idx, c_item in enumerate(compras_list, 1):
            if not c_item.get("activo", True):
                continue
            ws2.row_dimensions[p_row].height = 20
            bg_fill = fill_zebra_1 if idx % 2 == 1 else fill_zebra_2

            tk = c_item.get("ticker", "")
            nom = c_item.get("nombre", tk)
            f_cmp = c_item.get("fecha_compra", "Reciente")
            p_cmp = float(c_item.get("precio_compra", 0.0))
            cant = float(c_item.get("cantidad", 1.0))
            p_act = obtener_precio(tk) or p_cmp

            inv_tot = p_cmp * cant
            val_act = p_act * cant
            gan_usd = val_act - inv_tot
            gan_pct = ((p_act - p_cmp) / p_cmp) if p_cmp > 0 else 0.0

            t1_val = p_cmp * 1.15
            t2_val = p_cmp * 1.35
            t3_val = p_cmp * 1.50
            t4_val = p_cmp * 1.75
            t5_val = p_cmp * 2.00
            sl_val = p_cmp * 0.92

            # Cálculo de Trailing Stop Loss Dinámico según fase (Incluyendo Megatendencias Infinitas T6...TN)
            paso_mega = float(c_item.get('paso_megatendencia_pct', 50.0)) / 100.0
            if p_act >= (t5_val + p_cmp * paso_mega): # T6 o superior (>= +150%)
                n_extra = int(((p_act - p_cmp) / p_cmp - 1.0) / paso_mega)
                target_pct_previo = 100.0 + ((n_extra - 1) * paso_mega * 100.0)
                precio_sl_previo = p_cmp * (1 + target_pct_previo / 100.0)
                trailing_sl = f"{formatear_precio(precio_sl_previo)} (+{target_pct_previo:.0f}% Blindado T{5 + n_extra - 1})"
            elif p_act >= t5_val:
                trailing_sl = f"{formatear_precio(t4_val)} (+75% Blindado)"
            elif p_act >= t4_val:
                trailing_sl = f"{formatear_precio(t3_val)} (+50% Blindado)"
            elif p_act >= t3_val:
                trailing_sl = f"{formatear_precio(t2_val)} (+35% Blindado)"
            elif p_act >= t2_val:
                trailing_sl = f"{formatear_precio(t1_val)} (+15% Blindado)"
            elif p_act >= t1_val:
                trailing_sl = f"{formatear_precio(p_cmp)} (Break-Even 0%)"
            else:
                trailing_sl = f"{formatear_precio(sl_val)} (Inicial -8%)"

            fmt_p = "$#,##0.00" if p_cmp >= 1.0 else "$0.0000"

            p_vals = [
                (idx, Alignment(horizontal="center"), None, font_data_bold, bg_fill),
                (tk, Alignment(horizontal="center"), None, font_data_bold, bg_fill),
                (nom, Alignment(horizontal="left"), None, font_data, bg_fill),
                (f_cmp, Alignment(horizontal="center"), None, font_data, bg_fill),
                (p_cmp, Alignment(horizontal="right"), fmt_p, font_data, bg_fill),
                (p_act, Alignment(horizontal="right"), fmt_p, font_data_bold, bg_fill),
                (cant, Alignment(horizontal="right"), "#,##0.00", font_data, bg_fill),
                (inv_tot, Alignment(horizontal="right"), "$#,##0.00", font_data, bg_fill),
                (val_act, Alignment(horizontal="right"), "$#,##0.00", font_data_bold, bg_fill),
                (gan_usd, Alignment(horizontal="right"), "$#,##0.00;($#,##0.00);$0.00", font_buy_green if gan_usd >= 0 else font_no_red, fill_buy_green if gan_usd >= 0 else fill_no_red),
                (gan_pct, Alignment(horizontal="right"), "+0.00%;-0.00%;0.00%", font_buy_green if gan_pct >= 0 else font_no_red, fill_buy_green if gan_pct >= 0 else fill_no_red),
                (t1_val, Alignment(horizontal="right"), fmt_p, font_data_bold, bg_fill),
                (t2_val, Alignment(horizontal="right"), fmt_p, font_data_bold, bg_fill),
                (t3_val, Alignment(horizontal="right"), fmt_p, font_data_bold, bg_fill),
                (t4_val, Alignment(horizontal="right"), fmt_p, font_data_bold, bg_fill),
                (t5_val, Alignment(horizontal="right"), fmt_p, font_data_bold, bg_fill),
                (trailing_sl, Alignment(horizontal="center"), None, font_data_bold, fill_buy_green if p_act >= t1_val else fill_card_bg)
            ]

            for col_idx, (val, align, num_fmt, fnt, fill_c) in enumerate(p_vals, 1):
                cell_p = ws2.cell(row=p_row, column=col_idx)
                cell_p.value = val
                cell_p.alignment = align
                cell_p.font = fnt
                cell_p.fill = fill_c
                cell_p.border = thin_border
                if num_fmt:
                    cell_p.number_format = num_fmt

            p_row += 1

        ws2.auto_filter.ref = f"A3:Q{p_row-1}"
        ws2.freeze_panes = "A4"
    else:
        ws2.merge_cells("A4:Q5")
        no_pos = ws2["A4"]
        no_pos.value = "No hay compras registradas activas en Binance Spot actualmente. Registra tus operaciones en mis_compras_crypto.json o vía API."
        no_pos.font = font_data
        no_pos.alignment = Alignment(horizontal="center", vertical="center")

    # -------------------------------------------------------------
    # GUARDAR REPORTE EXCEL (ESCRITORIO LOCAL / NUBE SEGURO)
    # -------------------------------------------------------------
    nombre_archivo = "Crypto_Reporte_Gerencial_Directorio.xlsx"
    return guardar_reporte_excel_seguro(wb, nombre_archivo)

# ======================================================================================
# PUNTO DE EJECUCIÓN PRINCIPAL
# ======================================================================================

def ejecutar_monitoreo_unico_local(notificar_telegram=None, notificar_whatsapp=None):
    """
    Ejecuta el ciclo completo: Radar Multisectorial Cripto + Monitoreo de Portafolio + Exportación Excel.
    
    Parámetros:
    - notificar_telegram: bool o None.
      * Si es False (ejecución desde .BAT local): Genera el reporte Excel en el escritorio y NO satura Telegram.
      * Si es True (o si se detecta ejecución en GitHub Actions): Envía alertas de oportunidades y ventas vía Telegram Bot API.
    - notificar_whatsapp: alias de compatibilidad que mapea directamente a notificar_telegram.
    """
    if notificar_whatsapp is not None and notificar_telegram is None:
        notificar_telegram = notificar_whatsapp

    if notificar_telegram is None:
        # Detectar automáticamente si estamos en GitHub Actions
        es_github_actions = os.environ.get("GITHUB_ACTIONS") == "true"
        notificar_telegram = es_github_actions

    try:
        estado = cargar_estado()
    except Exception as e_est:
        print(f"⚠️ [AVISO ESTADO]: Error al cargar estado: {e_est}")
        estado = {"radar_ia": {}, "portafolio_ventas": {}}

    try:
        fng = obtener_sentimiento_mercado_fng()
    except Exception as e_fng:
        print(f"⚠️ [AVISO FNG]: Error al obtener Fear & Greed: {e_fng}")
        fng = {"valor": 50, "clasificacion": "Neutral"}
    
    if not notificar_telegram:
        print(" ℹ️  [MODO CONSULTA LOCAL]: Notificaciones de Telegram DESACTIVADAS.")
        print(" 📊 [MODO CONSULTA LOCAL]: Generación de Reporte Excel Gerencial en Escritorio ACTIVA.\n")
    else:
        print(" 🚀 [MODO NUBE / ALERTAS ACTIVAS]: Notificaciones de Telegram ACTIVADAS vía Telegram Bot API.\n")
    
    # 1. Radar Multisectorial de Oportunidades (Top Picks con Score >= 75 con barra de progreso)
    resultados = []
    try:
        resultados = ejecutar_radar_crypto(estado, notificar_telegram=notificar_telegram)
    except Exception as e_radar:
        print(f"❌ [ERROR RADAR]: Error en ejecución del radar: {e_radar}")
    
    # 2. Monitoreo de Portafolio Activo (Mis Compras en Binance Spot)
    try:
        evaluar_alertas_portafolio(estado, notificar_telegram=notificar_telegram)
    except Exception as e_port:
        print(f"❌ [ERROR PORTAFOLIO]: Error en monitoreo de portafolio: {e_port}")

    # Guardar persistencia de estado inmediatamente
    try:
        guardar_estado(estado)
    except Exception as e_guardar:
        print(f"⚠️ [AVISO PERSISTENCIA]: Error al guardar estado: {e_guardar}")
    
    # 3. Exportar Reporte Ejecutivo de Alta Dirección en Excel (Escritorio de Carlos)
    ruta_excel = "No disponible"
    try:
        ruta_excel = exportar_reporte_excel_gerencial(resultados, estado, fng)
    except Exception as e_excel:
        print(f"⚠️ [AVISO EXCEL]: Error al generar reporte Excel: {e_excel}")
    
    comprar_picks = [r['simbolo'] for r in resultados if isinstance(r, dict) and r.get('score', 0) >= 75][:5]
    picks_str = ", ".join(comprar_picks) if comprar_picks else "Mercado en consolidación"
    
    print("="*85)
    print(" ✨ RESUMEN EJECUTIVO:")
    print(f" 🟢 Oportunidades Listas para Compra (Score >= 75): {len(comprar_picks)} Activos ({picks_str})")
    print(f" 📊 Reporte Excel Gerencial: {ruta_excel}")
    print("="*85)
    print(" ✅ EJECUCIÓN FINALIZADA CON ÉXITO")
    print("="*85 + "\n")

def ejecutar_ciclo_alertas_github():
    """Punto de entrada explícito para GitHub Actions (envía alertas por Telegram) blindado contra caídas"""
    try:
        return ejecutar_monitoreo_unico_local(notificar_telegram=True)
    except Exception as e_crit:
        print(f"❌ [BLINDAJE CRÍTICO GITHUB ACTIONS]: Ocurrió una excepción no controlada: {e_crit}")
        import traceback
        traceback.print_exc()
        return None

if __name__ == "__main__":
    ejecutar_monitoreo_unico_local(notificar_telegram=False)

