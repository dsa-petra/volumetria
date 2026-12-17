import os
import re
import subprocess
import sys
import time


def instalar_dependencia(nome_pacote: str) -> None:
    """Instala uma dependência pelo pip e interrompe com uma mensagem útil em caso de falha."""
    resultado = subprocess.run(
        [sys.executable, "-m", "pip", "install", nome_pacote],
        capture_output=True,
        text=True,
        check=False,
    )
    if resultado.returncode != 0:
        detalhe = (resultado.stderr or resultado.stdout or "Erro desconhecido do pip").strip()
        raise RuntimeError(f"Não foi possível instalar '{nome_pacote}': {detalhe}")


try:
    import numpy as np  # type: ignore[import-not-found]
except ModuleNotFoundError:
    instalar_dependencia("numpy")
    import numpy as np  # type: ignore[import-not-found]
try:
    import pandas as pd  # type: ignore[import-not-found]
except ModuleNotFoundError:
    instalar_dependencia("pandas")
    import pandas as pd  # type: ignore[import-not-found]
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
import streamlit as st

st.set_page_config(
    page_title="DSA Soluções — Monitor de Nível de Diesel IoT",
    page_icon="⛽",
    layout="wide",
)

# Credenciais do Supabase

SUPABASE_URL = "https://sfvbwgmwyrfsnmehsjbt.supabase.co".rstrip("/")
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InNmdmJ3Z213eXJmc25tZWhzamJ0Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTMxMTIxMzcsImV4cCI6MjEwODY4ODEzN30.7o4pfXEAjBLuzJ598djf-VsdZ7-qj0fvePOn369REPM";

TABELA_LEITURAS = "leituras_nivel_agua"
TABELA_CONTROLE = "controle_tanque"
HEADERS_GET = {"apikey": SUPABASE_KEY}
HEADERS_PATCH = {
    "apikey": SUPABASE_KEY,
    "Content-Type": "application/json",
    "Prefer": "return=representation",
}


def localizar_logo() -> str | None:
    pasta_base = os.path.dirname(os.path.abspath(__file__))
    candidatos = [
        "logo_dsa.png.jpeg",
        "logo_dsa.jpeg",
        "logo_dsa.jpg",
        "logo_dsa.png",
        "logo.png",
        "logo.jpg",
    ]
    for nome in candidatos:
        caminho = os.path.join(pasta_base, nome)
        if os.path.exists(caminho):
            return caminho
    return None


def calcular_volume_cilindro_litros(
    altura_cm: pd.Series, diametro_cm: float, comprimento_cm: float
) -> pd.Series:
    r = diametro_cm / 2.0
    h = np.clip(altura_cm, 0.0, diametro_cm)
    cos_val = np.clip((r - h) / r, -1.0, 1.0)
    theta = np.arccos(cos_val)
    termo_raiz = np.maximum(0.0, 2.0 * r * h - h**2)
    area_cm2 = (r**2) * theta - (r - h) * np.sqrt(termo_raiz)
    return (area_cm2 * comprimento_cm) / 1000.0


def criar_gemeo_digital(
    diametro_cm: float,
    comprimento_cm: float,
    altura_bocal_cm: float,
    altura_diesel_cm: float,
    distancia_cm: float,
    volume_litros: float,
    capacidade_total_l: float,
    percentual: float,
    espaco_livre_l: float,
    alerta_crit: int,
    alerta_inter: int,
    data_hora_str: str,
) -> go.Figure:
    r = diametro_cm / 2.0
    h = float(np.clip(altura_diesel_cm, 0.0, diametro_cm))

    if percentual < alerta_crit:
        cor_hex = "#ef4444"
        cor_fill = "rgba(239, 68, 68, 0.65)"
        status_txt = "CRÍTICO"
    elif percentual < alerta_inter:
        cor_hex = "#f59e0b"
        cor_fill = "rgba(245, 158, 11, 0.68)"
        status_txt = "INTERMEDIÁRIO"
    else:
        cor_hex = "#10b981"
        cor_fill = "rgba(16, 185, 129, 0.65)"
        status_txt = "NORMAL"

    fig = make_subplots(
        rows=1,
        cols=2,
        column_widths=[0.64, 0.36],
        horizontal_spacing=0.06,
        subplot_titles=(
            f"Vista Lateral — Tanque ({comprimento_cm:.1f} cm × Ø {diametro_cm:.1f} cm)",
            f"Seção Transversal (Ø {diametro_cm:.1f} cm)",
        ),
    )

    # ==================== 1. VISTA LATERAL (COLUNA 1) ====================
    # Berços / suportes do tanque
    for bx in [comprimento_cm * 0.16, comprimento_cm * 0.78]:
        larg_suporte = comprimento_cm * 0.06
        fig.add_trace(
            go.Scatter(
                x=[bx, bx + larg_suporte, bx + larg_suporte, bx, bx],
                y=[-18, -18, 0, 0, -18],
                fill="toself",
                fillcolor="#475569",
                line=dict(color="#334155", width=1.5),
                hoverinfo="skip",
                showlegend=False,
            ),
            row=1,
            col=1,
        )

    # Corpo metálico do tanque (espaço vazio)
    fig.add_trace(
        go.Scatter(
            x=[0, comprimento_cm, comprimento_cm, 0, 0],
            y=[0, 0, diametro_cm, diametro_cm, 0],
            fill="toself",
            fillcolor="rgba(148, 163, 184, 0.14)",
            line=dict(color="#64748b", width=3),
            hoverinfo="skip",
            showlegend=False,
        ),
        row=1,
        col=1,
    )

    # Preenchimento dinâmico do diesel na vista lateral
    if h > 0:
        x_sup = np.linspace(0, comprimento_cm, 90)
        amp_onda = 1.6 if (4.0 < h < diametro_cm - 4.0) else 0.0
        y_sup = np.clip(h + amp_onda * np.sin(np.linspace(0, 6 * np.pi, 90)), 0, diametro_cm)

        x_poly = np.concatenate([[0], x_sup, [comprimento_cm, 0]])
        y_poly = np.concatenate([[0], y_sup, [0, 0]])

        fig.add_trace(
            go.Scatter(
                x=x_poly,
                y=y_poly,
                fill="toself",
                fillcolor=cor_fill,
                line=dict(color=cor_hex, width=2.5),
                name="Diesel",
                hovertemplate=(
                    f"<b>Volume:</b> {volume_litros:,.1f} L ({percentual:.1f}%)<br>"
                    f"<b>Altura diesel:</b> {h:.1f} cm<br>"
                    f"<b>Espaço livre:</b> {espaco_livre_l:,.1f} L<extra></extra>"
                ),
                showlegend=False,
            ),
            row=1,
            col=1,
        )

        # Linha horizontal de referência no nível exato do líquido
        fig.add_trace(
            go.Scatter(
                x=[0, comprimento_cm],
                y=[h, h],
                mode="lines",
                line=dict(color=cor_hex, width=2, dash="solid"),
                hoverinfo="skip",
                showlegend=False,
            ),
            row=1,
            col=1,
        )

    # Linha de referência de 50% (eixo central do cilindro)
    fig.add_trace(
        go.Scatter(
            x=[0, comprimento_cm],
            y=[r, r],
            mode="lines",
            line=dict(color="rgba(148, 163, 184, 0.55)", width=1.2, dash="dot"),
            hoverinfo="skip",
            showlegend=False,
        ),
        row=1,
        col=1,
    )

    # Sensor HC-SR04 no topo e feixe ultrassônico até o nível do diesel
    y_sensor = diametro_cm + max(altura_bocal_cm, 10.0)
    x_meio = comprimento_cm * 0.50

    fig.add_trace(
        go.Scatter(
            x=[x_meio, x_meio],
            y=[y_sensor, h],
            mode="lines",
            line=dict(color="#38bdf8", width=2, dash="dash"),
            hoverinfo="skip",
            showlegend=False,
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=[x_meio],
            y=[y_sensor],
            mode="markers+text",
            marker=dict(symbol="square", size=14, color="#0284c7", line=dict(color="#e0f2fe", width=1.5)),
            text=[f"Sensor HC-SR04 (Vazio: {distancia_cm:.1f} cm)"],
            textposition="top center",
            textfont=dict(size=11, color="#38bdf8"),
            hoverinfo="skip",
            showlegend=False,
        ),
        row=1,
        col=1,
    )

    # Seta dinâmica apontando para a linha do líquido com volume e percentual
    deslocamento_y = -46 if percentual < 68 else 46
    fig.add_annotation(
        x=comprimento_cm * 0.30,
        y=h,
        xref="x1",
        yref="y1",
        text=(
            f"<b>{volume_litros:,.0f} L  ({percentual:.1f}%)</b><br>"
            f"Lâmina: {h:.1f} cm | Livre: {espaco_livre_l:,.0f} L"
        ),
        showarrow=True,
        arrowhead=2,
        arrowsize=1.25,
        arrowwidth=2.5,
        arrowcolor=cor_hex,
        ax=45,
        ay=deslocamento_y,
        bgcolor="rgba(15, 23, 42, 0.92)",
        bordercolor=cor_hex,
        borderwidth=2,
        borderpad=7,
        font=dict(color="#f8fafc", size=12),
    )

    # Marcação discreta do centro (50%)
    fig.add_annotation(
        x=comprimento_cm * 0.98,
        y=r,
        xref="x1",
        yref="y1",
        text="50% (Eixo)",
        showarrow=False,
        xanchor="right",
        yshift=9,
        font=dict(size=10, color="#94a3b8"),
    )

    # ==================== 2. CORTE TRANSVERSAL CIRCULAR (COLUNA 2) ====================
    ang_circ = np.linspace(0, 2 * np.pi, 240)
    xc = r * np.cos(ang_circ)
    yc = r + r * np.sin(ang_circ)

    # Parede circular do tanque
    fig.add_trace(
        go.Scatter(
            x=xc,
            y=yc,
            fill="toself",
            fillcolor="rgba(148, 163, 184, 0.14)",
            line=dict(color="#64748b", width=3),
            hoverinfo="skip",
            showlegend=False,
        ),
        row=1,
        col=2,
    )

    # Segmento circular preenchido com diesel
    if h >= diametro_cm:
        fig.add_trace(
            go.Scatter(
                x=xc,
                y=yc,
                fill="toself",
                fillcolor=cor_fill,
                line=dict(color=cor_hex, width=2.5),
                hoverinfo="skip",
                showlegend=False,
            ),
            row=1,
            col=2,
        )
    elif h > 0:
        alpha = float(np.arcsin(np.clip((h - r) / r, -1.0, 1.0)))
        ang_liq = np.linspace(np.pi - alpha, 2 * np.pi + alpha, 160)
        xs_liq = np.append(r * np.cos(ang_liq), r * np.cos(np.pi - alpha))
        ys_liq = np.append(r + r * np.sin(ang_liq), h)

        fig.add_trace(
            go.Scatter(
                x=xs_liq,
                y=ys_liq,
                fill="toself",
                fillcolor=cor_fill,
                line=dict(color=cor_hex, width=2.5),
                hoverinfo="skip",
                showlegend=False,
            ),
            row=1,
            col=2,
        )

    # Indicador central dinâmico dentro do corte circular
    fig.add_annotation(
        x=0,
        y=r,
        xref="x2",
        yref="y2",
        text=(
            f"<b>{percentual:.1f}%</b><br>"
            f"{volume_litros:,.0f} L<br>"
            f"<span style='font-size:10px;color:{cor_hex}'>● {status_txt}</span>"
        ),
        showarrow=False,
        bgcolor="rgba(15, 23, 42, 0.86)",
        bordercolor=cor_hex,
        borderwidth=1.8,
        borderpad=8,
        font=dict(color="#f8fafc", size=14),
    )

    # Seta apontando para o nível exato na borda direita do corte circular
    x_borda_h = float(np.sqrt(max(0.0, r**2 - (h - r) ** 2)))
    fig.add_annotation(
        x=x_borda_h,
        y=h,
        xref="x2",
        yref="y2",
        text=f"<b>{h:.1f} cm</b>",
        showarrow=True,
        arrowhead=2,
        arrowwidth=2,
        arrowcolor=cor_hex,
        ax=38,
        ay=0,
        font=dict(color=cor_hex, size=11),
    )

    topo_y = y_sensor + 30.0
    fig.update_xaxes(
        range=[-comprimento_cm * 0.04, comprimento_cm * 1.04],
        title_text="Comprimento (cm)",
        showgrid=False,
        zeroline=False,
        row=1,
        col=1,
    )
    fig.update_yaxes(
        range=[-26, topo_y],
        title_text="Altura (cm)",
        showgrid=True,
        gridcolor="rgba(148, 163, 184, 0.14)",
        zeroline=False,
        row=1,
        col=1,
    )

    fig.update_xaxes(
        range=[-r * 1.38, r * 1.52],
        showgrid=False,
        zeroline=False,
        showticklabels=False,
        scaleanchor="y2",
        scaleratio=1,
        row=1,
        col=2,
    )
    fig.update_yaxes(
        range=[-26, topo_y],
        showgrid=False,
        zeroline=False,
        showticklabels=False,
        row=1,
        col=2,
    )

    fig.update_layout(
        height=430,
        margin=dict(l=20, r=20, t=58, b=35),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(15, 23, 42, 0.30)",
        title=dict(
            text=(
                f"Gêmeo Digital do Tanque de Diesel — Capacidade: {capacidade_total_l:,.1f} L "
                f"| Referência: {data_hora_str}"
            ),
            font=dict(size=15),
        ),
    )
    return fig


def carregar_controle() -> dict:
    url = f"{SUPABASE_URL}/rest/v1/{TABELA_CONTROLE}"
    params = {"id": "eq.1", "select": "inspecionar_agora,horarios_agendados"}
    resp = requests.get(url, headers=HEADERS_GET, params=params, timeout=10)
    resp.raise_for_status()
    dados = resp.json()
    if dados:
        return dados[0]
    raise RuntimeError(
        "A linha id=1 não foi encontrada em 'controle_tanque' ou o RLS está bloqueando a leitura."
    )


def atualizar_controle(payload: dict) -> None:
    url = f"{SUPABASE_URL}/rest/v1/{TABELA_CONTROLE}?id=eq.1"
    resp = requests.patch(url, headers=HEADERS_PATCH, json=payload, timeout=10)
    resp.raise_for_status()
    if not resp.json():
        raise RuntimeError(
            "O Supabase não aplicou a alteração em 'controle_tanque'. "
            "Verifique se o RLS foi desativado no SQL Editor."
        )


def validar_horarios(texto: str) -> tuple[bool, str]:
    bruto = [h.strip() for h in texto.split(",") if h.strip()]
    if not bruto:
        return True, ""
    padrao = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
    validos = []
    for item in bruto:
        if not padrao.match(item):
            return (
                False,
                f"Horário inválido: '{item}'. Use o formato HH:MM (ex.: 07:00, 12:00, 18:00).",
            )
        if item not in validos:
            validos.append(item)
    return True, ",".join(sorted(validos))


def carregar_dados(limite: int = 1000) -> pd.DataFrame:
    url = f"{SUPABASE_URL}/rest/v1/{TABELA_LEITURAS}"
    params = {"select": "*", "order": "created_at.desc", "limit": limite}
    resp = requests.get(url, headers=HEADERS_GET, params=params, timeout=10)
    resp.raise_for_status()
    dados = resp.json()

    if not dados:
        return pd.DataFrame()

    df = pd.DataFrame(dados)
    df["created_at"] = (
        pd.to_datetime(df["created_at"], utc=True)
        .dt.tz_convert("America/Sao_Paulo")
        .dt.tz_localize(None)
    )
    for col in ["id", "distancia_cm", "nivel_agua_cm", "percentual", "volume_litros"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if "origem" not in df.columns:
        df["origem"] = "—"
    else:
        df["origem"] = df["origem"].fillna("—")

    return df.sort_values("created_at").reset_index(drop=True)


def disparar_inspecao_e_aguardar(ultimo_id_antes) -> tuple[bool, str]:
    atualizar_controle({"inspecionar_agora": True})

    for _ in range(14):
        time.sleep(1)
        ctrl = carregar_controle()
        if not ctrl.get("inspecionar_agora", True):
            df_novo = carregar_dados(limite=5)
            if not df_novo.empty:
                novo_id = df_novo["id"].max()
                if ultimo_id_antes is None or novo_id > ultimo_id_antes:
                    dist = df_novo.iloc[-1]["distancia_cm"]
                    return (
                        True,
                        f"Inspeção concluída e gravada no Supabase! Distância lida: {dist:.1f} cm",
                    )
            return (
                False,
                "O ESP32 recebeu o comando pelo Wi-Fi, mas o sensor HC-SR04 não retornou leitura válida. "
                "Veja o detalhe no Monitor Serial da Arduino IDE.",
            )

    atualizar_controle({"inspecionar_agora": False})
    return (
        False,
        "Sem resposta do ESP32 em 14 segundos. Confira no Monitor Serial se o ESP32 mostrou 'Wi-Fi OK!'.",
    )


if "aviso_inspecao" not in st.session_state:
    st.session_state["aviso_inspecao"] = None

try:
    controle_atual = carregar_controle()
except Exception as e:
    st.error(f"Erro ao conectar na tabela '{TABELA_CONTROLE}': {e}")
    st.stop()

logo_caminho = localizar_logo()

with st.sidebar:
    if logo_caminho:
        st.image(logo_caminho, use_container_width=True)
        logo_exibicao = logo_caminho
    else:
        logo_upload = st.file_uploader(
            "Logo da empresa (ou salve logo_dsa.png.jpeg na pasta VOLUMETRIA)",
            type=["png", "jpg", "jpeg"],
        )
        logo_exibicao = logo_upload
        if logo_exibicao is not None:
            st.image(logo_exibicao, use_container_width=True)

    st.divider()
    st.header("Parâmetros do Tanque")
    modo = st.radio(
        "Modo de acompanhamento",
        ["Tanque Diesel (Gêmeo Digital)", "Bancada (Distância)"],
    )

    diametro_cm = st.number_input(
        "Diâmetro interno (cm)", 50.0, 500.0, 191.0, step=0.5, format="%.1f"
    )
    comprimento_cm = st.number_input(
        "Comprimento do cilindro (cm)", 50.0, 2000.0, 551.5, step=0.5, format="%.1f"
    )
    altura_bocal_cm = st.number_input(
        "Altura do bocal acima do tanque (cm)",
        0.0,
        100.0,
        0.0,
        step=0.5,
        help="Distância entre a chapa superior do cilindro e a face do sensor ultrassônico.",
    )

    altura_sensor_cm = diametro_cm + altura_bocal_cm
    capacidade_total_l = (np.pi * ((diametro_cm / 2.0) ** 2) * comprimento_cm) / 1000.0

    st.caption(
        f"Medidas: **{diametro_cm / 100:.2f} m × {comprimento_cm / 100:.4f} m**  \n"
        f"Capacidade total teórica: **{capacidade_total_l:,.1f} L**"
    )
    alerta_crit, alerta_inter = st.slider(
        "Faixas visuais (%): Crítico e Intermediário", 5, 95, (25, 50)
    )

    st.divider()
    st.subheader("⏰ Horários Automáticos")
    horarios_input = st.text_input(
        "Horários de medição (HH:MM)",
        value=controle_atual.get("horarios_agendados", "07:00,12:00,18:00"),
    )
    if st.button("Salvar horários no ESP32", use_container_width=True):
        ok_val, resultado = validar_horarios(horarios_input)
        if not ok_val:
            st.error(resultado)
        else:
            try:
                atualizar_controle({"horarios_agendados": resultado})
                st.session_state["aviso_inspecao"] = (
                    "success",
                    f"Horários salvos: {resultado if resultado else 'Somente inspeção manual'}",
                )
                st.rerun()
            except Exception as e:
                st.error(f"Erro ao salvar horários: {e}")

    st.divider()
    limite = st.slider("Limite máximo de registros carregados", 50, 2000, 1000, step=50)
    auto_refresh = st.toggle("Atualizar tela automaticamente (15s)", value=False)
    if st.button("Recarregar histórico", use_container_width=True):
        st.rerun()

# Cabeçalho principal com a marca DSA Soluções
col_logo_top, col_titulo_top = st.columns([1.2, 4.8], vertical_alignment="center")
with col_logo_top:
    if logo_exibicao is not None:
        st.image(logo_exibicao, use_container_width=True)
with col_titulo_top:
    st.title("⛽ Monitor de Nível de Diesel — Gêmeo Digital IoT")
    st.caption("DSA Soluções • Engenharia & Visão Computacional | Tanque Cilíndrico Horizontal (Ø 191 cm × 551,5 cm)")

try:
    df_atual = carregar_dados(limite)
except Exception as e:
    st.error(f"Erro ao consultar '{TABELA_LEITURAS}': {e}")
    st.stop()

col_btn, col_info = st.columns([1.3, 2.7])
with col_btn:
    clicar_inspecionar = st.button(
        "🔍 Inspecionar Tanque Agora",
        type="primary",
        use_container_width=True,
    )
with col_info:
    horarios_ativos = controle_atual.get("horarios_agendados", "")
    texto_agenda = (
        horarios_ativos.replace(",", " • ")
        if horarios_ativos
        else "Desativado (apenas manual)"
    )
    st.info(f"**Medições agendadas (Brasília + WhatsApp):** {texto_agenda}")

if clicar_inspecionar:
    ultimo_id = df_atual["id"].max() if not df_atual.empty else None
    try:
        sucesso, mensagem = disparar_inspecao_e_aguardar(ultimo_id)
        st.session_state["aviso_inspecao"] = ("success" if sucesso else "warning", mensagem)
        st.rerun()
    except Exception as e:
        st.session_state["aviso_inspecao"] = ("error", f"Erro ao enviar comando: {e}")
        st.rerun()

if st.session_state["aviso_inspecao"]:
    tipo, msg = st.session_state["aviso_inspecao"]
    if tipo == "success":
        st.success(msg)
    elif tipo == "warning":
        st.warning(msg)
    else:
        st.error(msg)


def renderizar_dados():
    try:
        df = carregar_dados(limite)
    except Exception as e:
        st.error(f"Erro ao atualizar dados: {e}")
        return

    if df.empty:
        st.warning(
            "Nenhuma inspeção gravada ainda. Clique em **Inspecionar Tanque Agora** para registrar a primeira medição."
        )
        return

    # ==================== FILTRO COM CALENDÁRIO INTERATIVO ====================
    data_min = df["created_at"].min().date()
    data_max = df["created_at"].max().date()
    origens_disp = sorted(df["origem"].dropna().astype(str).unique().tolist())

    st.markdown("### 📅 Filtro de Período e Origem")
    col_cal, col_orig, col_qtd = st.columns([1.8, 1.8, 1.0])
    with col_cal:
        periodo = st.date_input(
            "Selecione o período no calendário",
            value=(data_min, data_max),
            min_value=data_min,
            max_value=data_max,
            format="DD/MM/YYYY",
        )
    with col_orig:
        origens_sel = st.multiselect(
            "Filtrar por origem da leitura",
            options=origens_disp,
            default=origens_disp,
        )

    if isinstance(periodo, tuple):
        if len(periodo) == 2:
            dt_ini, dt_fim = periodo
        elif len(periodo) == 1:
            dt_ini = dt_fim = periodo[0]
        else:
            dt_ini, dt_fim = data_min, data_max
    else:
        dt_ini = dt_fim = periodo

    mascara_data = (df["created_at"].dt.date >= dt_ini) & (df["created_at"].dt.date <= dt_fim)
    mascara_orig = df["origem"].astype(str).isin(origens_sel) if origens_sel else True
    df_f = df[mascara_data & mascara_orig].copy().reset_index(drop=True)

    with col_qtd:
        st.metric("Medições no filtro", f"{len(df_f)}")

    if df_f.empty:
        st.info("Nenhuma leitura encontrada para o intervalo de datas e filtros selecionados.")
        return

    st.divider()

    ultima = df_f.iloc[-1]
    anterior = df_f.iloc[-2] if len(df_f) > 1 else ultima

    if modo == "Bancada (Distância)":
        c1, c2, c3, c4 = st.columns(4)
        c1.metric(
            "Última Distância",
            f"{ultima['distancia_cm']:.1f} cm",
            f"{ultima['distancia_cm'] - anterior['distancia_cm']:+.1f} cm",
        )
        c2.metric("Mín / Máx", f"{df_f['distancia_cm'].min():.1f} / {df_f['distancia_cm'].max():.1f} cm")
        c3.metric("Origem", str(ultima["origem"]))
        c4.metric("Data / Hora", ultima["created_at"].strftime("%d/%m/%Y %H:%M:%S"))

        fig = px.line(
            df_f,
            x="created_at",
            y="distancia_cm",
            markers=True,
            title="Medições Registradas no Período — Bancada (cm)",
            labels={"created_at": "Data/Hora", "distancia_cm": "Distância (cm)"},
        )
        fig.update_layout(height=380, margin=dict(l=20, r=20, t=50, b=20))
        st.plotly_chart(fig, use_container_width=True)
    else:
        df_f["altura_diesel_cm"] = (altura_sensor_cm - df_f["distancia_cm"]).clip(0.0, diametro_cm)
        df_f["litros_calc"] = calcular_volume_cilindro_litros(
            df_f["altura_diesel_cm"], diametro_cm, comprimento_cm
        )
        df_f["perc_calc"] = (df_f["litros_calc"] / capacidade_total_l) * 100.0
        df_f["espaco_livre_l"] = (capacidade_total_l - df_f["litros_calc"]).clip(lower=0.0)

        u = df_f.iloc[-1]
        a = df_f.iloc[-2] if len(df_f) > 1 else u

        if u["perc_calc"] < alerta_crit:
            st.error(
                f"🔴 Nível crítico: {u['litros_calc']:,.0f} L ({u['perc_calc']:.1f}%) — "
                f"espaço livre: {u['espaco_livre_l']:,.0f} L."
            )
        elif u["perc_calc"] < alerta_inter:
            st.warning(
                f"🟡 Nível intermediário: {u['litros_calc']:,.0f} L ({u['perc_calc']:.1f}%) — "
                f"espaço livre: {u['espaco_livre_l']:,.0f} L."
            )
        else:
            st.success(
                f"🟢 Nível normal: {u['litros_calc']:,.0f} L ({u['perc_calc']:.1f}%) — "
                f"espaço livre: {u['espaco_livre_l']:,.0f} L."
            )

        c1, c2, c3, c4 = st.columns(4)
        c1.metric(
            "Volume de Diesel",
            f"{u['litros_calc']:,.0f} L",
            f"{u['litros_calc'] - a['litros_calc']:+.0f} L",
        )
        c2.metric(
            "Ocupação Real",
            f"{u['perc_calc']:.1f}%",
            f"{u['perc_calc'] - a['perc_calc']:+.1f}%",
        )
        c3.metric(
            "Altura do Diesel",
            f"{u['altura_diesel_cm']:.1f} cm",
            f"Vazio: {u['distancia_cm']:.1f} cm",
        )
        c4.metric(
            "Última Aferição no Filtro",
            u["created_at"].strftime("%d/%m %H:%M"),
            str(u["origem"]),
        )

        # Gêmeo Digital completo do tanque horizontal + corte circular
        fig_gemeo = criar_gemeo_digital(
            diametro_cm=diametro_cm,
            comprimento_cm=comprimento_cm,
            altura_bocal_cm=altura_bocal_cm,
            altura_diesel_cm=float(u["altura_diesel_cm"]),
            distancia_cm=float(u["distancia_cm"]),
            volume_litros=float(u["litros_calc"]),
            capacidade_total_l=float(capacidade_total_l),
            percentual=float(u["perc_calc"]),
            espaco_livre_l=float(u["espaco_livre_l"]),
            alerta_crit=alerta_crit,
            alerta_inter=alerta_inter,
            data_hora_str=u["created_at"].strftime("%d/%m/%Y %H:%M"),
        )
        st.plotly_chart(fig_gemeo, use_container_width=True)

        # Histórico temporal filtrado pelo calendário
        fig_hist = px.area(
            df_f,
            x="created_at",
            y="litros_calc",
            markers=True,
            title=f"Histórico de Volume de Diesel ({dt_ini.strftime('%d/%m/%Y')} a {dt_fim.strftime('%d/%m/%Y')})",
            labels={"created_at": "Data/Hora", "litros_calc": "Volume (L)"},
        )
        fig_hist.update_yaxes(range=[0, capacidade_total_l * 1.05])
        fig_hist.update_layout(height=340, margin=dict(l=20, r=20, t=50, b=20))
        st.plotly_chart(fig_hist, use_container_width=True)

    with st.expander("Histórico filtrado e exportação CSV", expanded=True):
        colunas_visiveis = [
            c
            for c in [
                "created_at",
                "origem",
                "distancia_cm",
                "altura_diesel_cm",
                "litros_calc",
                "perc_calc",
                "espaco_livre_l",
            ]
            if c in df_f.columns
        ]
        df_tab = df_f.sort_values("created_at", ascending=False)
        st.dataframe(
            df_tab[colunas_visiveis] if colunas_visiveis else df_tab,
            use_container_width=True,
            hide_index=True,
        )
        st.download_button(
            "Baixar CSV do período filtrado",
            data=df_tab.to_csv(index=False).encode("utf-8"),
            file_name=f"inspecoes_diesel_{dt_ini.strftime('%Y%m%d')}_{dt_fim.strftime('%Y%m%d')}.csv",
            mime="text/csv",
        )


if hasattr(st, "fragment") and auto_refresh:
    @st.fragment(run_every=15)
    def loop_painel():
        renderizar_dados()

    loop_painel()
else:
    renderizar_dados()
