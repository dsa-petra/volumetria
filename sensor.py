import math
import time
from datetime import timedelta, timezone

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

# =========================================================================
# CONFIGURAÇÃO DA PÁGINA E PALETA DSA SOLUÇÕES
# =========================================================================
st.set_page_config(
    page_title="DSA Soluções — Monitor de Nível de Diesel IoT",
    page_icon="⛽",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Paleta DSA Soluções (ajuste aqui se quiser trocar algum tom exato da logo)
COR_FUNDO       = "#0A1628"  # Azul-marinho profundo
COR_CARD        = "#11223A"  # Azul-petróleo escuro para cartões
COR_BORDA       = "#233B5D"  # Borda metálica sutil
COR_PRIMARIA    = "#0EA5E9"  # Azul-tech DSA
COR_DESTAQUE    = "#F59E0B"  # Âmbar/dourado industrial
COR_TEXTO       = "#F8FAFC"  # Branco de alto contraste
COR_TEXTO_SEC   = "#CBD5E1"  # Cinza-gelo legível


def obter_segredo(chave: str, padrao: str) -> str:
    try:
        return st.secrets.get(chave, padrao)
    except Exception:
        return padrao


SUPABASE_URL = obter_segredo("SUPABASE_URL", "https://sfvbwgmwyrfsnmehsjbt.supabase.co")
SUPABASE_KEY = obter_segredo(
    "SUPABASE_KEY",
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InNmdmJ3Z213eXJmc25tZWhzamJ0Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTMxMTIxMzcsImV4cCI6MjEwODY4ODEzN30.7o4pfXEAjBLuzJ598djf-VsdZ7-qj0fvePOn369REPM",
)
FUSO_BR = timezone(timedelta(hours=-3))
BETA_DIESEL = 0.00084  # Coeficiente de expansão térmica volumétrica do diesel (/°C)

# =========================================================================
# CSS DE ALTO CONTRASTE (BLINDADO PARA CELULAR E DESKTOP)
# =========================================================================
st.markdown(
    f"""
    <style>
    /* Fundo global e cabeçalho */
    .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {{
        background-color: {COR_FUNDO} !important;
        color: {COR_TEXTO} !important;
    }}
    section[data-testid="stSidebar"] {{
        background-color: #07101E !important;
        border-right: 1px solid {COR_BORDA} !important;
    }}

    /* Garante contraste alto em todos os títulos, rótulos e textos nativos */
    h1, h2, h3, h4, h5, h6,
    .stMarkdown p, .stMarkdown li, .stCaption,
    [data-testid="stWidgetLabel"] p,
    [data-testid="stWidgetLabel"] label,
    [data-testid="stMetricLabel"] p,
    [data-testid="stMetricValue"],
    [data-testid="stMetricDelta"],
    div[role="radiogroup"] label p {{
        color: {COR_TEXTO} !important;
    }}
    [data-testid="stMetricLabel"] p, .stCaption {{
        color: {COR_TEXTO_SEC} !important;
    }}

    /* Campos de entrada (data, número, multiselect) com fundo escuro e letra branca */
    [data-baseweb="input"] > div,
    [data-baseweb="select"] > div,
    .stDateInput input,
    .stNumberInput input {{
        background-color: {COR_CARD} !important;
        color: {COR_TEXTO} !important;
        border: 1px solid {COR_BORDA} !important;
        border-radius: 8px !important;
    }}
    .stNumberInput button {{
        background-color: #1B3152 !important;
        color: {COR_TEXTO} !important;
        border-color: {COR_BORDA} !important;
    }}

    /* Abas (Tabs) */
    button[data-baseweb="tab"] {{
        color: {COR_TEXTO_SEC} !important;
        background-color: transparent !important;
    }}
    button[data-baseweb="tab"][aria-selected="true"] {{
        color: {COR_PRIMARIA} !important;
        border-bottom-color: {COR_PRIMARIA} !important;
        font-weight: 700 !important;
    }}

    /* Cabeçalho DSA Soluções */
    .dsa-header {{
        background: linear-gradient(135deg, #0D1E38 0%, #142C4F 100%);
        border: 1px solid {COR_BORDA};
        border-left: 5px solid {COR_PRIMARIA};
        border-radius: 14px;
        padding: 18px 22px;
        margin-bottom: 16px;
    }}
    .dsa-badge {{
        display: inline-block;
        background: rgba(14, 165, 233, 0.18);
        color: #7DD3FC;
        border: 1px solid {COR_PRIMARIA};
        border-radius: 999px;
        padding: 2px 10px;
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        margin-bottom: 6px;
    }}
    .dsa-title {{ font-size: 26px; font-weight: 800; color: {COR_TEXTO}; margin: 0; line-height: 1.2; }}
    .dsa-sub {{ font-size: 13px; color: {COR_TEXTO_SEC}; margin-top: 6px; }}

    /* Cartões KPI */
    .kpi-card {{
        background: {COR_CARD};
        border: 1px solid {COR_BORDA};
        border-top: 3px solid {COR_PRIMARIA};
        border-radius: 12px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }}
    .kpi-card-amber {{ border-top-color: {COR_DESTAQUE}; }}
    .kpi-label {{ font-size: 11px; font-weight: 700; color: {COR_TEXTO_SEC}; text-transform: uppercase; letter-spacing: 0.06em; }}
    .kpi-value {{ font-size: 25px; font-weight: 800; color: #FFFFFF; margin: 4px 0 3px; }}
    .kpi-delta {{ font-size: 12px; color: #7DD3FC; font-weight: 500; }}

    /* Banner de status */
    .status-banner {{
        border-radius: 10px;
        padding: 12px 16px;
        font-weight: 600;
        font-size: 14px;
        margin-bottom: 14px;
        line-height: 1.45;
    }}
    .st-verde {{ background: rgba(16, 185, 129, 0.16); border: 1px solid #10B981; color: #A7F3D0; }}
    .st-amarelo {{ background: rgba(245, 158, 11, 0.18); border: 1px solid #F59E0B; color: #FDE68A; }}
    .st-vermelho {{ background: rgba(239, 68, 68, 0.20); border: 1px solid #EF4444; color: #FECACA; }}

    /* Cartão do Gêmeo Digital */
    .twin-box {{
        background: {COR_CARD};
        border: 1px solid {COR_BORDA};
        border-radius: 14px;
        padding: 16px;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


# =========================================================================
# FUNÇÕES DE CÁLCULO (COM CORREÇÃO DE INCLINAÇÃO) E API SUPABASE
# =========================================================================
def headers_supabase(json_body: bool = False) -> dict:
    h = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}
    if json_body:
        h["Content-Type"] = "application/json"
        h["Prefer"] = "return=minimal"
    return h


def area_segmento_circular(h: np.ndarray, diametro_cm: float) -> np.ndarray:
    r = diametro_cm / 2.0
    h_clip = np.clip(h, 0.0, diametro_cm)
    cos_val = np.clip((r - h_clip) / r, -1.0, 1.0)
    theta = np.arccos(cos_val)
    termo_raiz = np.maximum(0.0, 2.0 * r * h_clip - h_clip * h_clip)
    return (r * r * theta) - ((r - h_clip) * np.sqrt(termo_raiz))


def calcular_volume_cilindro_horizontal(
    altura_sensor_cm: float,
    diametro_cm: float,
    comprimento_cm: float,
    desnivel_ref_cm: float = 0.0,
    dist_sensor_visita_cm: float = 551.5,
    pos_sensor_cm: float = 0.0,
    fatias: int = 100,
) -> float:
    cap_total = (math.pi * ((diametro_cm / 2.0) ** 2) * comprimento_cm) / 1000.0
    if abs(desnivel_ref_cm) < 0.01 or dist_sensor_visita_cm <= 0.0:
        area = float(area_segmento_circular(np.array([float(altura_sensor_cm)]), diametro_cm)[0])
        return max(0.0, min(cap_total, (area * comprimento_cm) / 1000.0))

    inclinacao = desnivel_ref_cm / dist_sensor_visita_cm
    dx = comprimento_cm / fatias
    x = (np.arange(fatias) + 0.5) * dx
    h_local = float(altura_sensor_cm) - (x - pos_sensor_cm) * inclinacao
    areas = area_segmento_circular(h_local, diametro_cm)
    volume_l = float(np.sum(areas) * dx / 1000.0)
    return max(0.0, min(cap_total, volume_l))


def calcular_v20(volume_l: float, temp_c: float | None, beta: float = BETA_DIESEL) -> float | None:
    if temp_c is None or pd.isna(temp_c):
        return None
    return volume_l * (1.0 - beta * (float(temp_c) - 20.0))


def gerar_svg_gemeo_digital(
    pct: float,
    vol_l: float,
    cap_l: float,
    lamina_sensor_cm: float,
    lamina_regua_cm: float,
    temp_str: str,
    bocal_cm: float,
    cor_liquido: str,
) -> str:
    pct_clip = max(0.0, min(100.0, pct))
    altura_liq = (pct_clip / 100.0) * 160.0
    y_liq = 215.0 - altura_liq

    html = f"""
<div class="twin-box">
<svg viewBox="0 0 360 250" width="100%" xmlns="http://www.w3.org/2000/svg">
<defs>
<clipPath id="clipTanque">
<rect x="30" y="55" width="300" height="160" rx="52" ry="52" />
</clipPath>
<linearGradient id="gradLiq" x1="0" y1="0" x2="0" y2="1">
<stop offset="0%" stop-color="{cor_liquido}" stop-opacity="0.92"/>
<stop offset="100%" stop-color="{cor_liquido}" stop-opacity="0.55"/>
</linearGradient>
</defs>
<rect x="92" y="26" width="36" height="32" rx="4" fill="#1E3A5F" stroke="#7DD3FC" stroke-width="2"/>
<rect x="98" y="18" width="24" height="10" rx="3" fill="#0EA5E9"/>
<text x="136" y="36" fill="#7DD3FC" font-size="11" font-weight="700" font-family="sans-serif">Sensor + DS18B20 (Bocal {bocal_cm:.1f} cm)</text>
<text x="136" y="49" fill="#CBD5E1" font-size="10" font-family="sans-serif">Temp.: {temp_str}</text>
<rect x="30" y="55" width="300" height="160" rx="52" ry="52" fill="#07101E" stroke="#64748B" stroke-width="3"/>
<g clip-path="url(#clipTanque)">
<rect x="30" y="{y_liq:.1f}" width="300" height="{altura_liq + 4:.1f}" fill="url(#gradLiq)"/>
<line x1="30" y1="{y_liq:.1f}" x2="330" y2="{y_liq:.1f}" stroke="#FFFFFF" stroke-width="2" stroke-opacity="0.85"/>
</g>
<line x1="20" y1="95" x2="28" y2="95" stroke="#94A3B8" stroke-width="1.5"/>
<line x1="18" y1="135" x2="28" y2="135" stroke="#F8FAFC" stroke-width="2"/>
<line x1="20" y1="175" x2="28" y2="175" stroke="#94A3B8" stroke-width="1.5"/>
<text x="15" y="138" text-anchor="end" fill="#CBD5E1" font-size="9" font-family="sans-serif">50%</text>
<rect x="96" y="102" width="168" height="66" rx="10" fill="#0A1628" fill-opacity="0.82" stroke="#334155" stroke-width="1.2"/>
<text x="180" y="129" text-anchor="middle" fill="#FFFFFF" font-size="22" font-weight="800" font-family="sans-serif">{vol_l:,.0f} L</text>
<text x="180" y="150" text-anchor="middle" fill="#7DD3FC" font-size="13" font-weight="700" font-family="sans-serif">{pct_clip:.1f}% de {cap_l:,.0f} L</text>
<text x="34" y="238" fill="#CBD5E1" font-size="11" font-weight="600" font-family="sans-serif">Lâmina Sensor: {lamina_sensor_cm:.1f} cm</text>
<text x="326" y="238" text-anchor="end" fill="#FDE68A" font-size="11" font-weight="700" font-family="sans-serif">Régua (Visita): {lamina_regua_cm:.1f} cm</text>
</svg>
</div>
"""
    return "".join(line.strip() for line in html.splitlines())


        <!-- Pescoço / Bocal do sensor (12 cm) -->
        <rect x="92" y="26" width="36" height="32" rx="4" fill="#1E3A5F" stroke="#7DD3FC" stroke-width="2"/>
        <rect x="98" y="18" width="24" height="10" rx="3" fill="#0EA5E9"/>
        <text x="136" y="36" fill="#7DD3FC" font-size="11" font-weight="700" font-family="sans-serif">
          Sensor + DS18B20 (Bocal {bocal_cm:.1f} cm)
        </text>
        <text x="136" y="49" fill="#CBD5E1" font-size="10" font-family="sans-serif">
          Temp.: {temp_str}
        </text>

        <!-- Corpo do tanque cilíndrico -->
        <rect x="30" y="55" width="300" height="160" rx="52" ry="52" fill="#07101E" stroke="#64748B" stroke-width="3"/>

        <!-- Diesel interno -->
        <g clip-path="url(#clipTanque)">
          <rect x="30" y="{y_liq:.1f}" width="300" height="{altura_liq + 4:.1f}" fill="url(#gradLiq)"/>
          <line x1="30" y1="{y_liq:.1f}" x2="330" y2="{y_liq:.1f}" stroke="#FFFFFF" stroke-width="2" stroke-opacity="0.85"/>
        </g>

        <!-- Régua lateral de referência (25%, 50%, 75%) -->
        <line x1="20" y1="95" x2="28" y2="95" stroke="#94A3B8" stroke-width="1.5"/>
        <line x1="18" y1="135" x2="28" y2="135" stroke="#F8FAFC" stroke-width="2"/>
        <line x1="20" y1="175" x2="28" y2="175" stroke="#94A3B8" stroke-width="1.5"/>
        <text x="15" y="138" text-anchor="end" fill="#CBD5E1" font-size="9" font-family="sans-serif">50%</text>

        <!-- Leitura central de alto contraste -->
        <rect x="96" y="102" width="168" height="66" rx="10" fill="#0A1628" fill-opacity="0.82" stroke="#334155" stroke-width="1.2"/>
        <text x="180" y="129" text-anchor="middle" fill="#FFFFFF" font-size="22" font-weight="800" font-family="sans-serif">
          {vol_l:,.0f} L
        </text>
        <text x="180" y="150" text-anchor="middle" fill="#7DD3FC" font-size="13" font-weight="700" font-family="sans-serif">
          {pct_clip:.1f}% de {cap_l:,.0f} L
        </text>

        <!-- Rodapé técnico -->
        <text x="34" y="238" fill="#CBD5E1" font-size="11" font-weight="600" font-family="sans-serif">
          Lâmina Sensor: {lamina_sensor_cm:.1f} cm
        </text>
        <text x="326" y="238" text-anchor="end" fill="#FDE68A" font-size="11" font-weight="700" font-family="sans-serif">
          Régua (Visita): {lamina_regua_cm:.1f} cm
        </text>
      </svg>
    </div>
    """


@st.cache_data(ttl=15)
def carregar_leituras(limite: int = 2000) -> pd.DataFrame:
    url = f"{SUPABASE_URL}/rest/v1/leituras_nivel_agua?select=*&order=id.desc&limit={limite}"
    try:
        r = requests.get(url, headers=headers_supabase(), timeout=10)
        r.raise_for_status()
        dados = r.json()
        if not dados:
            return pd.DataFrame()
        df = pd.DataFrame(dados)

        col_data = next(
            (c for c in ["criado_em", "created_at", "data_hora", "timestamp"] if c in df.columns),
            None,
        )
        if col_data is None:
            st.error(f"Coluna de data não encontrada em leituras_nivel_agua. Colunas atuais: {list(df.columns)}")
            return pd.DataFrame()

        df["criado_em"] = pd.to_datetime(df[col_data], utc=True, errors="coerce").dt.tz_convert(FUSO_BR)
        for col in [
            "distancia_cm",
            "nivel_agua_cm",
            "percentual",
            "volume_litros",
            "temperatura_c",
            "volume_20c_litros",
            "velocidade_som_ms",
        ]:
            if col not in df.columns:
                df[col] = np.nan
            df[col] = pd.to_numeric(df[col], errors="coerce")
        if "origem" not in df.columns:
            df["origem"] = "Desconhecida"
        return df.sort_values("criado_em").reset_index(drop=True)
    except Exception as e:
        st.error(f"Erro ao carregar leituras do Supabase: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=15)
def carregar_abastecimentos(limite: int = 500) -> pd.DataFrame:
    url = f"{SUPABASE_URL}/rest/v1/eventos_abastecimento?select=*&order=id.desc&limit={limite}"
    try:
        r = requests.get(url, headers=headers_supabase(), timeout=10)
        if r.status_code == 404:
            return pd.DataFrame()
        r.raise_for_status()
        dados = r.json()
        if not dados:
            return pd.DataFrame()
        df = pd.DataFrame(dados)
        col_data = next(
            (c for c in ["criado_em", "created_at", "data_hora", "timestamp"] if c in df.columns),
            None,
        )
        if col_data:
            df["criado_em"] = pd.to_datetime(df[col_data], utc=True, errors="coerce").dt.tz_convert(FUSO_BR)
        for col in [
            "volume_inicial_l",
            "volume_final_l",
            "volume_movimentado_l",
            "volume_20c_movimentado_l",
            "nivel_inicial_cm",
            "nivel_final_cm",
            "temperatura_c",
            "duracao_segundos",
        ]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        return df
    except Exception:
        return pd.DataFrame()


def obter_controle_tanque() -> dict:
    url = f"{SUPABASE_URL}/rest/v1/controle_tanque?id=eq.1&select=inspecionar_agora,horarios_agendados"
    try:
        r = requests.get(url, headers=headers_supabase(), timeout=8)
        if r.status_code == 200 and r.json():
            return r.json()[0]
    except Exception:
        pass
    return {"inspecionar_agora": False, "horarios_agendados": "07:00,12:00,18:00"}


def solicitar_inspecao_remota() -> bool:
    url = f"{SUPABASE_URL}/rest/v1/controle_tanque?id=eq.1"
    try:
        r = requests.patch(url, headers=headers_supabase(True), json={"inspecionar_agora": True}, timeout=8)
        return 200 <= r.status_code < 300
    except Exception:
        return False


# =========================================================================
# BARRA LATERAL (PARÂMETROS DO TANQUE — PESCOÇO PADRÃO 12,0 CM)
# =========================================================================
with st.sidebar:
    st.markdown("### ⛽ DSA Soluções")
    st.caption("Telemetria IoT • Engenharia & Automação")
    st.divider()

    st.markdown("#### Parâmetros do Tanque")
    diametro_cm = st.number_input("Diâmetro interno (cm)", min_value=20.0, max_value=500.0, value=191.0, step=0.5)
    comprimento_cm = st.number_input("Comprimento do cilindro (cm)", min_value=50.0, max_value=2000.0, value=551.5, step=0.5)
    altura_bocal_cm = st.number_input(
        "Altura do pescoço/bocal acima do tanque (cm)",
        min_value=0.0,
        max_value=150.0,
        value=12.0,
        step=0.1,
    )
    beta_termico = st.number_input("Fator dilatação diesel (β /°C)", min_value=0.00010, max_value=0.00200, value=BETA_DIESEL, format="%.5f")

    st.divider()
    st.markdown("#### Inclinação do Tanque")
    desnivel_ref_cm = st.number_input(
        "Desnível: sensor abaixo da visita (cm)",
        min_value=-50.0,
        max_value=50.0,
        value=8.5,
        step=0.1,
    )
    dist_sensor_visita_cm = st.number_input(
        "Distância sensor ↔ ponto da régua (cm)",
        min_value=10.0,
        max_value=2000.0,
        value=300.0,
        step=1.0,
    )
    pos_sensor_cm = st.number_input(
        "Distância da ponta mais baixa até o sensor (cm)",
        min_value=0.0,
        max_value=2000.0,
        value=100.0,
        step=1.0,
    )

    st.divider()
    st.markdown("#### Gatilhos do Semáforo")
    gatilho_verde = st.slider("Nível Normal — Verde acima de (%)", 30, 90, 50)
    gatilho_amarelo = st.slider("Nível Atenção — Amarelo acima de (%)", 5, gatilho_verde - 5, 25)

    if st.button("🔄 Atualizar Dados Agora", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

capacidade_total_l = calcular_volume_cilindro_horizontal(diametro_cm, diametro_cm, comprimento_cm)
altura_sensor_cm = diametro_cm + altura_bocal_cm
controle = obter_controle_tanque()

# =========================================================================
# CABEÇALHO E COMANDO REMOTO
# =========================================================================
st.markdown(
    f"""
    <div class="dsa-header">
        <div class="dsa-badge">DSA Soluções • Telemetria Industrial</div>
        <div class="dsa-title">⛽ Monitor de Nível de Diesel — Gêmeo Digital</div>
        <div class="dsa-sub">
            Ultrassom RCWL-1655 + Compensação Térmica DS18B20 + Inclinação ({desnivel_ref_cm:+.1f} cm) + Pescoço ({altura_bocal_cm:.1f} cm) |
            Ø {diametro_cm:.1f} cm × {comprimento_cm:.1f} cm • {capacidade_total_l:,.0f} L
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

col_btn, col_ag = st.columns([1.1, 1.9])
with col_btn:
    if st.button("🔴 Inspecionar Tanque Agora", type="primary", use_container_width=True):
        df_antes = carregar_leituras(5)
        ultimo_id_antes = int(df_antes["id"].max()) if not df_antes.empty else 0
        if solicitar_inspecao_remota():
            with st.spinner("Comando enviado ao ESP32! Aguardando leitura com temperatura..."):
                chegou = False
                for _ in range(18):
                    time.sleep(1)
                    st.cache_data.clear()
                    df_check = carregar_leituras(5)
                    if not df_check.empty and int(df_check["id"].max()) > ultimo_id_antes:
                        chegou = True
                        break
                    ctrl_atual = obter_controle_tanque()
                    if not ctrl_atual.get("inspecionar_agora", True):
                        break
                if chegou:
                    st.success("Nova leitura recebida e gravada no Supabase!")
                    st.rerun()
                else:
                    st.warning("ESP32 não retornou nova leitura em 18 segundos. Confira o Wi-Fi ou sensor no Monitor Serial.")
        else:
            st.error("Falha ao enviar comando ao Supabase.")

with col_ag:
    horarios_fmt = " • ".join([h.strip() for h in str(controle.get("horarios_agendados", "")).split(",") if h.strip()])
    st.info(f"🕒 **Agendamentos (Brasília):** {horarios_fmt or 'Não configurado'}  |  🛡️ **Anti-vibração:** > 20s")

# =========================================================================
# CARREGAMENTO E RECÁLCULO
# =========================================================================
df_raw = carregar_leituras()
df_abast = carregar_abastecimentos()

if df_raw.empty:
    st.warning("Ainda não há leituras registradas na tabela `leituras_nivel_agua`.")
    st.stop()

df = df_raw.copy()
df["altura_calc_cm"] = (altura_sensor_cm - df["distancia_cm"]).clip(lower=0.0, upper=diametro_cm)
df["lamina_visita_cm"] = (df["altura_calc_cm"] - desnivel_ref_cm).clip(lower=0.0, upper=diametro_cm)
df["volume_calc_l"] = df["altura_calc_cm"].apply(
    lambda h: calcular_volume_cilindro_horizontal(
        h,
        diametro_cm,
        comprimento_cm,
        desnivel_ref_cm=desnivel_ref_cm,
        dist_sensor_visita_cm=dist_sensor_visita_cm,
        pos_sensor_cm=pos_sensor_cm,
    )
)
df["percentual_calc"] = (df["volume_calc_l"] / capacidade_total_l) * 100.0
df["volume_20c_calc"] = df.apply(
    lambda row: calcular_v20(row["volume_calc_l"], row["temperatura_c"], beta_termico),
    axis=1,
)
df["desvio_termico_l"] = df["volume_calc_l"] - df["volume_20c_calc"]
df["oscilacao_l"] = df["volume_calc_l"].diff().fillna(0.0)
df["oscilacao_abs_l"] = df["oscilacao_l"].abs()
df["data_br"] = df["criado_em"].dt.date
df["hora_num"] = df["criado_em"].dt.hour

# =========================================================================
# FILTROS DE PERÍODO E ORIGEM
# =========================================================================
st.markdown("### 🗓️ Filtro de Período e Origem")
f1, f2, f3 = st.columns([1.3, 1.5, 0.7])

min_data = df["data_br"].min()
max_data = df["data_br"].max()
with f1:
    periodo = st.date_input(
        "Selecione o período no calendário",
        value=(min_data, max_data),
        min_value=min_data,
        max_value=max_data,
    )
with f2:
    origens_disp = sorted(df["origem"].dropna().unique().tolist())
    origens_sel = st.multiselect("Filtrar por origem da leitura", origens_disp, default=origens_disp)

if isinstance(periodo, tuple) and len(periodo) == 2:
    d_ini, d_fim = periodo
else:
    d_ini = d_fim = periodo if not isinstance(periodo, tuple) else periodo[0]

df_filt = df[(df["data_br"] >= d_ini) & (df["data_br"] <= d_fim) & (df["origem"].isin(origens_sel))].copy()
with f3:
    st.metric("Medições no filtro", len(df_filt))

if df_filt.empty:
    st.warning("Nenhuma leitura encontrada para o filtro selecionado.")
    st.stop()

# =========================================================================
# STATUS ATUAL E KPIS PRINCIPAIS
# =========================================================================
ult = df_filt.iloc[-1]
vol_atual = float(ult["volume_calc_l"])
pct_atual = float(ult["percentual_calc"])
livre_l = max(0.0, capacidade_total_l - vol_atual)
temp_atual = ult["temperatura_c"]
v20_atual = ult["volume_20c_calc"]
desvio_atual = (vol_atual - v20_atual) if pd.notna(v20_atual) else None
temp_str = f"{temp_atual:.1f} °C" if pd.notna(temp_atual) else "-- °C"

if pct_atual >= gatilho_verde:
    classe_st, cor_sem, txt_sem, cor_liq = "st-verde", "🟢", "Nível Normal", "#10B981"
elif pct_atual >= gatilho_amarelo:
    classe_st, cor_sem, txt_sem, cor_liq = "st-amarelo", "🟡", "Nível de Atenção — Programar Compra", "#F59E0B"
else:
    classe_st, cor_sem, txt_sem, cor_liq = "st-vermelho", "🔴", "Nível Crítico — Abastecimento Urgente", "#EF4444"

ultima_hora_txt = ult["criado_em"].strftime("%d/%m/%Y %H:%M:%S")
hora_curta_txt = ult["criado_em"].strftime("%d/%m %H:%M:%S")
st.markdown(
    f"""
    <div class="status-banner {classe_st}">
        {cor_sem} {txt_sem}: {vol_atual:,.0f} L ({pct_atual:.1f}%) — Espaço livre: {livre_l:,.0f} L
        &nbsp;|&nbsp; 🌡️ Temp.: {temp_str}
        &nbsp;|&nbsp; Régua (Visita): {ult['lamina_visita_cm']:.1f} cm
        &nbsp;|&nbsp; Captura: {ultima_hora_txt} ({ult['origem']})
    </div>
    """,
    unsafe_allow_html=True,
)

k1, k2, k3, k4, k5 = st.columns(5)
with k1:
    st.markdown(
        f"""<div class="kpi-card">
            <div class="kpi-label">Volume Real Corrigido</div>
            <div class="kpi-value">{vol_atual:,.0f} L</div>
            <div class="kpi-delta">{pct_atual:.1f}% • Sensor {ult['altura_calc_cm']:.1f} cm | Régua {ult['lamina_visita_cm']:.1f} cm</div>
        </div>""",
        unsafe_allow_html=True,
    )
with k2:
    v20_str = f"{v20_atual:,.0f} L" if pd.notna(v20_atual) else "Aguardando DS18B20"
    desv_str = f"Desvio térmico: {desvio_atual:+.1f} L" if desvio_atual is not None else "Sem leitura térmica"
    st.markdown(
        f"""<div class="kpi-card">
            <div class="kpi-label">Volume Padrão (20 °C)</div>
            <div class="kpi-value">{v20_str}</div>
            <div class="kpi-delta">{desv_str}</div>
        </div>""",
        unsafe_allow_html=True,
    )
with k3:
    vel_str = (
        f"Som {ult['velocidade_som_ms']:.1f} m/s"
        if pd.notna(ult["velocidade_som_ms"])
        else (f"Som {331.3 + 0.606 * temp_atual:.1f} m/s" if pd.notna(temp_atual) else "Aguardando DS18B20")
    )
    st.markdown(
        f"""<div class="kpi-card kpi-card-amber">
            <div class="kpi-label">Temperatura na Leitura</div>
            <div class="kpi-value">{temp_str}</div>
            <div class="kpi-delta">Em {hora_curta_txt} • {vel_str}</div>
        </div>""",
        unsafe_allow_html=True,
    )
with k4:
    st.markdown(
        f"""<div class="kpi-card">
            <div class="kpi-label">Espaço Livre / Distância</div>
            <div class="kpi-value">{livre_l:,.0f} L</div>
            <div class="kpi-delta">Distância vazio: {ult['distancia_cm']:.1f} cm</div>
        </div>""",
        unsafe_allow_html=True,
    )
with k5:
    df_abast_filt = (
        df_abast[(df_abast["criado_em"].dt.date >= d_ini) & (df_abast["criado_em"].dt.date <= d_fim)]
        if not df_abast.empty and "criado_em" in df_abast.columns
        else pd.DataFrame()
    )
    qtd_abast = len(df_abast_filt)
    tot_mov = df_abast_filt["volume_movimentado_l"].abs().sum() if not df_abast_filt.empty else 0.0
    st.markdown(
        f"""<div class="kpi-card kpi-card-amber">
            <div class="kpi-label">Abastecimentos (> 20s)</div>
            <div class="kpi-value">{qtd_abast}</div>
            <div class="kpi-delta">Movimentado: {tot_mov:,.0f} L</div>
        </div>""",
        unsafe_allow_html=True,
    )

# =========================================================================
# GÊMEO DIGITAL (SVG DO TANQUE) E EVOLUÇÃO VOLUME × TEMPERATURA
# =========================================================================
c_left, c_right = st.columns([1.05, 1.95])

with c_left:
    st.markdown("#### 🛢️ Gêmeo Digital do Tanque")
    st.markdown(
        gerar_svg_gemeo_digital(
            pct=pct_atual,
            vol_l=vol_atual,
            cap_l=capacidade_total_l,
            lamina_sensor_cm=float(ult["altura_calc_cm"]),
            lamina_regua_cm=float(ult["lamina_visita_cm"]),
            temp_str=temp_str,
            bocal_cm=altura_bocal_cm,
            cor_liquido=cor_liq,
        ),
        unsafe_allow_html=True,
    )

with c_right:
    st.markdown("#### 📈 Evolução: Volume Corrigido × Volume 20 °C × Temperatura")
    fig_ts = go.Figure()
    fig_ts.add_trace(
        go.Scatter(
            x=df_filt["criado_em"],
            y=df_filt["volume_calc_l"],
            name="Volume Real (L)",
            mode="lines+markers",
            line=dict(color=COR_PRIMARIA, width=2.5),
            hovertemplate="%{y:,.1f} L",
        )
    )
    if df_filt["volume_20c_calc"].notna().any():
        fig_ts.add_trace(
            go.Scatter(
                x=df_filt["criado_em"],
                y=df_filt["volume_20c_calc"],
                name="Volume 20 °C (L)",
                mode="lines",
                line=dict(color="#10B981", width=2, dash="dash"),
                hovertemplate="%{y:,.1f} L",
            )
        )
    if df_filt["temperatura_c"].notna().any():
        fig_ts.add_trace(
            go.Scatter(
                x=df_filt["criado_em"],
                y=df_filt["temperatura_c"],
                name="Temperatura (°C)",
                mode="lines+markers",
                yaxis="y2",
                line=dict(color=COR_DESTAQUE, width=2),
                hovertemplate="%{y:.1f} °C",
            )
        )
    fig_ts.update_layout(
        height=330,
        hovermode="x unified",
        paper_bgcolor=COR_CARD,
        plot_bgcolor=COR_FUNDO,
        font={"color": COR_TEXTO},
        margin=dict(l=10, r=10, t=20, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(title="Volume (L)", gridcolor=COR_BORDA),
        yaxis2=dict(title="Temperatura (°C)", overlaying="y", side="right", showgrid=False),
        xaxis=dict(gridcolor=COR_BORDA),
    )
    st.plotly_chart(fig_ts, use_container_width=True)

# =========================================================================
# MAPA DE CALOR: TEMPERATURA × NÍVEL DE DIESEL × OSCILAÇÕES
# =========================================================================
st.divider()
st.markdown("### 🌡️ Mapa de Calor — Variação de Temperatura × Nível de Diesel e Oscilações")

df_temp = df_filt[df_filt["temperatura_c"].notna()].copy()

if df_temp.empty:
    st.info("Aguardando leituras com temperatura do DS18B20 para preencher o mapa de calor.")
else:
    tab_hm1, tab_hm2, tab_hm3 = st.tabs(
        [
            "🔥 Matriz Temperatura × Nível (Oscilação em L)",
            "🕒 Mapa Térmico por Hora × Dia",
            "🎯 Dispersão: Temperatura × Desvio Térmico",
        ]
    )

    with tab_hm1:
        n_bins = min(8, max(2, int(df_temp["temperatura_c"].nunique())))
        df_temp["faixa_temp"] = pd.cut(df_temp["temperatura_c"], bins=n_bins, precision=1, duplicates="drop")
        df_temp["faixa_nivel"] = pd.cut(
            df_temp["percentual_calc"],
            bins=[0, 20, 40, 60, 80, 100],
            labels=["0-20%", "20-40%", "40-60%", "60-80%", "80-100%"],
            include_lowest=True,
        )
        matriz_osc = df_temp.pivot_table(
            index="faixa_temp",
            columns="faixa_nivel",
            values="oscilacao_abs_l",
            aggfunc="mean",
            observed=False,
        )
        matriz_cnt = df_temp.pivot_table(
            index="faixa_temp",
            columns="faixa_nivel",
            values="volume_calc_l",
            aggfunc="count",
            observed=False,
        ).fillna(0)

        y_labels = [str(i) + " °C" for i in matriz_osc.index]
        x_labels = [str(c) for c in matriz_osc.columns]
        z_vals = matriz_osc.values
        text_vals = [
            [
                f"{z_vals[i, j]:.0f} L<br>({int(matriz_cnt.values[i, j])} leit.)" if not np.isnan(z_vals[i, j]) else ""
                for j in range(len(x_labels))
            ]
            for i in range(len(y_labels))
        ]

        fig_hm1 = go.Figure(
            data=go.Heatmap(
                z=z_vals,
                x=x_labels,
                y=y_labels,
                text=text_vals,
                texttemplate="%{text}",
                colorscale="Turbo",
                colorbar=dict(title="Oscilação Média (L)"),
            )
        )
        fig_hm1.update_layout(
            height=380,
            paper_bgcolor=COR_CARD,
            plot_bgcolor=COR_FUNDO,
            font={"color": COR_TEXTO},
            xaxis_title="Faixa de Nível do Tanque (%)",
            yaxis_title="Faixa de Temperatura (°C)",
            margin=dict(l=15, r=15, t=20, b=15),
        )
        st.plotly_chart(fig_hm1, use_container_width=True)

    with tab_hm2:
        df_temp["dia_str"] = df_temp["criado_em"].dt.strftime("%d/%m")
        piv_temp = df_temp.pivot_table(index="dia_str", columns="hora_num", values="temperatura_c", aggfunc="mean")
        piv_vol = df_temp.pivot_table(index="dia_str", columns="hora_num", values="volume_calc_l", aggfunc="mean")

        hover_txt = [
            [
                f"Dia: {dia} às {hr:02d}h<br>Temp média: {piv_temp.loc[dia, hr]:.1f} °C<br>Volume médio: {piv_vol.loc[dia, hr]:,.0f} L"
                if pd.notna(piv_temp.loc[dia, hr])
                else ""
                for hr in piv_temp.columns
            ]
            for dia in piv_temp.index
        ]

        fig_hm2 = go.Figure(
            data=go.Heatmap(
                z=piv_temp.values,
                x=[f"{int(h):02d}h" for h in piv_temp.columns],
                y=piv_temp.index.tolist(),
                text=hover_txt,
                hoverinfo="text",
                colorscale="Inferno",
                colorbar=dict(title="Temp (°C)"),
            )
        )
        fig_hm2.update_layout(
            height=360,
            paper_bgcolor=COR_CARD,
            plot_bgcolor=COR_FUNDO,
            font={"color": COR_TEXTO},
            xaxis_title="Hora do Dia (Brasília)",
            yaxis_title="Data",
            margin=dict(l=15, r=15, t=20, b=15),
        )
        st.plotly_chart(fig_hm2, use_container_width=True)

    with tab_hm3:
        fig_sc = go.Figure(
            data=go.Scatter(
                x=df_temp["temperatura_c"],
                y=df_temp["desvio_termico_l"],
                mode="markers",
                marker=dict(
                    size=10,
                    color=df_temp["percentual_calc"],
                    colorscale="Viridis",
                    showscale=True,
                    colorbar=dict(title="Nível (%)"),
                ),
                text=df_temp["criado_em"].dt.strftime("%d/%m %H:%M"),
                hovertemplate="Data: %{text}<br>Temp: %{x:.1f} °C<br>Desvio (Vreal - V20): %{y:+.1f} L<extra></extra>",
            )
        )
        fig_sc.add_hline(y=0, line_dash="dash", line_color="#94A3B8")
        fig_sc.update_layout(
            height=360,
            paper_bgcolor=COR_CARD,
            plot_bgcolor=COR_FUNDO,
            font={"color": COR_TEXTO},
            xaxis_title="Temperatura Interna (°C)",
            yaxis_title="Desvio Térmico: Volume Real − Volume 20 °C (L)",
            margin=dict(l=15, r=15, t=20, b=15),
        )
        st.plotly_chart(fig_sc, use_container_width=True)

# =========================================================================
# PAINEL DE ABASTECIMENTOS CONFIRMADOS (> 20 SEGUNDOS)
# =========================================================================
st.divider()
st.markdown("### 🚛 Registro de Abastecimentos Confirmados (Variação Sustentada > 20s)")

if df_abast_filt.empty:
    st.info(
        "Nenhum abastecimento confirmado neste período. "
        "Oscilações rápidas que retornam ao nível normal em até 20 segundos são filtradas automaticamente como vibração."
    )
else:
    saidas = df_abast_filt[df_abast_filt["volume_movimentado_l"] < 0]["volume_movimentado_l"].abs().sum()
    entradas = df_abast_filt[df_abast_filt["volume_movimentado_l"] > 0]["volume_movimentado_l"].sum()

    a1, a2, a3 = st.columns(3)
    a1.metric("Eventos Confirmados", len(df_abast_filt))
    a2.metric("Saída para Frota (Abastecimentos)", f"{saidas:,.1f} L")
    a3.metric("Entrada no Tanque (Descargas)", f"{entradas:,.1f} L")

    fig_ab = go.Figure(
        data=go.Bar(
            x=df_abast_filt["criado_em"].dt.strftime("%d/%m %H:%M"),
            y=df_abast_filt["volume_movimentado_l"],
            marker_color=["#EF4444" if v < 0 else "#10B981" for v in df_abast_filt["volume_movimentado_l"]],
            text=[f"{v:+.0f} L" for v in df_abast_filt["volume_movimentado_l"]],
            textposition="outside",
        )
    )
    fig_ab.update_layout(
        height=280,
        paper_bgcolor=COR_CARD,
        plot_bgcolor=COR_FUNDO,
        font={"color": COR_TEXTO},
        yaxis_title="Litros Movimentados (+ Entrada / - Saída)",
        margin=dict(l=15, r=15, t=25, b=15),
    )
    st.plotly_chart(fig_ab, use_container_width=True)

    cols_ab = [
        "data_evento",
        "hora_inicio",
        "hora_fim",
        "duracao_segundos",
        "tipo_evento",
        "volume_inicial_l",
        "volume_final_l",
        "volume_movimentado_l",
        "volume_20c_movimentado_l",
        "temperatura_c",
        "origem",
    ]
    cols_ab_ok = [c for c in cols_ab if c in df_abast_filt.columns]
    st.dataframe(df_abast_filt[cols_ab_ok], use_container_width=True, hide_index=True)

    st.download_button(
        "⬇️ Exportar Abastecimentos (CSV)",
        data=df_abast_filt[cols_ab_ok].to_csv(index=False).encode("utf-8-sig"),
        file_name=f"abastecimentos_tanque_{d_ini}_{d_fim}.csv",
        mime="text/csv",
    )

# =========================================================================
# HISTÓRICO DETALHADO DE TELEMETRIA
# =========================================================================
st.divider()
st.markdown("### 📋 Histórico de Leituras (Data/Hora × Nível × Temperatura no Momento)")

tabela_show = df_filt[
    [
        "criado_em",
        "origem",
        "temperatura_c",
        "distancia_cm",
        "altura_calc_cm",
        "lamina_visita_cm",
        "volume_calc_l",
        "volume_20c_calc",
        "percentual_calc",
    ]
].sort_values("criado_em", ascending=False).copy()

tabela_show["criado_em"] = tabela_show["criado_em"].dt.strftime("%d/%m/%Y %H:%M:%S")
tabela_show.columns = [
    "Data/Hora (BR)",
    "Origem",
    "Temperatura (°C)",
    "Distância (cm)",
    "Lâmina Sensor (cm)",
    "Lâmina Régua (cm)",
    "Volume Real (L)",
    "Volume 20°C (L)",
    "Nível (%)",
]

st.dataframe(tabela_show, use_container_width=True, hide_index=True)
st.download_button(
    "⬇️ Exportar Leituras (CSV)",
    data=tabela_show.to_csv(index=False).encode("utf-8-sig"),
    file_name=f"telemetria_diesel_{d_ini}_{d_fim}.csv",
    mime="text/csv",
)
