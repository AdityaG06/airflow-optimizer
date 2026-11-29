"""Dashboard presentation only; shared tokens, typography and Plotly styling."""

BG, PANEL, SECONDARY, BORDER = "#111820", "#1E2933", "#19232D", "#35414B"
TEXT, MUTED, BLUE, TEAL, AMBER = "#E3E5E3", "#A0AAB1", "#8298AA", "#A5AC98", "#BC9263"
FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif'

CSS = """<style>
:root {--af-bg:BG; --af-surface:PANEL; --af-side:SECONDARY; --af-rule:BORDER; --af-text:TEXT; --af-muted:MUTED;}
html, body, [data-testid="stApp"], [data-testid="stMarkdownContainer"], input, button {font-family:FONT;}
[data-testid="stAppViewContainer"] {background:var(--af-bg); color:var(--af-text);}
[data-testid="stSidebar"] {background:var(--af-side); border-right:1px solid var(--af-rule);}
[data-testid="stSidebar"][aria-expanded="true"] {min-width:232px !important; width:232px !important; max-width:232px !important;}
[data-testid="stSidebarContent"] {padding-top:.5rem;}
[data-testid="stToolbarActions"], [data-testid="stAppDeployButton"], [data-testid="stMainMenu"] {display:none;}
[data-testid="stSidebarCollapseButton"] {visibility:visible; opacity:1;}
[data-testid="stExpandSidebarButton"] {color:var(--af-text); background:var(--af-side); border:1px solid var(--af-rule); border-radius:3px;}
[data-testid="stExpandSidebarButton"]::after {content:"Open navigation"; font-size:.8rem; padding:0 .5rem;}
[data-testid="stSidebarCollapseButton"] button::after {content:"Close"; font-size:.75rem; padding-left:.25rem;}
[data-testid="stExpandSidebarButton"]:focus-visible {outline:2px solid #8298AA; outline-offset:2px;}
[data-testid="stHeader"] {background:transparent;}
[data-testid="stMainBlockContainer"] {max-width:1500px; padding:2.7rem 2.5rem 3rem;}
[data-testid="stMetric"] {background:transparent; border-left:1px solid var(--af-rule); border-radius:0; padding:.15rem .9rem .4rem;}
[data-testid="stMetricLabel"] {color:var(--af-muted); font-size:.78rem;}
[data-testid="stMetricValue"] {font-size:1.65rem; font-weight:450; font-variant-numeric:tabular-nums; letter-spacing:-.025em; line-height:1.25;}
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stDataFrame"] {border-color:var(--af-rule) !important; border-radius:3px !important;}
[data-testid="stDataFrame"] {border:1px solid var(--af-rule); overflow:hidden;}
[data-baseweb="select"] > div, [data-testid="stNumberInputContainer"], [data-testid="stBaseButton-primary"] {border-radius:3px !important;}
[data-testid="stBaseButton-primary"] {background:var(--af-surface); color:var(--af-text); border:1px solid #8298AA; box-shadow:none;}
[data-testid="stBaseButton-primary"]:hover {background:#35414B; border-color:var(--af-text);}
[data-testid="stAlert"] {border-radius:2px; background:var(--af-surface); border-left:2px solid #BC9263;}
[data-testid="stSidebar"] [role="radiogroup"] {gap:.15rem;}
[data-testid="stSidebar"] label[data-baseweb="radio"] {padding:.45rem .55rem; width:100%; border-left:2px solid transparent; border-radius:0; color:var(--af-muted);}
[data-testid="stSidebar"] label[data-baseweb="radio"] > div:first-child {display:none;}
[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) {border-left-color:#8298AA; background:var(--af-surface); color:var(--af-text);}
[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:focus-visible) {outline:1px solid #8298AA;}
[data-testid="stSidebar"] label[data-baseweb="radio"]:hover {background:var(--af-surface);}
[data-testid="stSidebar"] label[data-baseweb="radio"] p {color:inherit; font-size:.84rem;}
hr {border-color:var(--af-rule) !important;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color:var(--af-muted) !important; font-size:.84rem !important; line-height:1.55;}
.af-header {display:flex; justify-content:space-between; gap:1.5rem; margin-bottom:1rem; padding-bottom:.8rem; border-bottom:1px solid var(--af-rule);}
.af-header-main {flex:1; min-width:0;}
.af-header h1 {font-family:FONT; font-size:1.5rem; font-weight:550; letter-spacing:-.025em; margin:.4rem 0 .5rem; line-height:1.25;}
.af-eyebrow {color:var(--af-muted); font-size:.75rem; margin-bottom:.25rem;}
.af-deck {color:var(--af-muted); font-size:.85rem; line-height:1.5; max-width:800px;}
.af-context {color:var(--af-muted); font-size:.7rem; text-align:right; white-space:nowrap; padding-top:.15rem;}
.af-section {font-size:.86rem; font-weight:500; color:var(--af-text); border-bottom:1px solid var(--af-rule); padding-bottom:.5rem; margin:.8rem 0 .25rem;}
.af-chart-title, .af-panel-title {font-size:.88rem; font-weight:550; color:var(--af-text); margin:.15rem 0 .3rem;}
.af-wordmark {color:var(--af-text); font-size:1.2rem; font-weight:550; letter-spacing:-.03em;}
.af-subbrand, .af-coverage {color:var(--af-muted); font-size:.72rem; line-height:1.7;}
.af-coverage {border-top:1px solid var(--af-rule); padding-top:1rem; margin-top:1rem;}
.af-notice {border-left:2px solid #BC9263; padding:.5rem .8rem; color:var(--af-muted); font-size:.8rem; line-height:1.5; margin:.5rem 0;}
.af-status {color:var(--af-muted); font-size:.8rem; line-height:1.7; font-variant-numeric:tabular-nums;}
.af-status strong {color:var(--af-text); font-weight:500;}
.af-report-lead {font-size:1.15rem; font-weight:500; margin:.15rem 0 .6rem;}
.af-report-copy {color:var(--af-muted); font-size:.9rem; line-height:1.65; max-width:900px; margin-bottom:.6rem;}
.af-workspace-status {color:var(--af-muted); font-size:.84rem; padding:.4rem 0 .7rem; border-bottom:1px solid var(--af-rule); margin-bottom:.75rem;}
.af-workspace-status strong {color:var(--af-text); font-weight:550;}
@media(max-width:800px) {.af-header {flex-direction:column; gap:.5rem;} .af-context {text-align:left; white-space:normal;} [data-testid="stMainBlockContainer"] {padding:3rem 1rem;}}
</style>"""
for name in ("SECONDARY", "BORDER", "PANEL", "TEXT", "MUTED", "FONT", "BG"):
    CSS = CSS.replace(name, globals()[name])


def style_figure(fig, height, kind=None):
    """Apply visual overrides without changing data, bins, ranges or hover definitions."""
    fig.update_layout(title=None, height=height, template="plotly_dark", paper_bgcolor=BG,
                      plot_bgcolor=BG, font=dict(family="Arial, sans-serif", size=12, color=TEXT),
                      margin=dict(l=12, r=18, t=16, b=24), colorway=[BLUE, TEAL],
                      legend=dict(orientation="h", y=1.1, x=0),
                      hoverlabel=dict(bgcolor=PANEL, bordercolor=BORDER, font_color=TEXT))
    fig.update_xaxes(gridcolor="#26313A", zerolinecolor=BORDER, linecolor=BORDER,
                     tickfont=dict(color=MUTED), title_font=dict(color=MUTED, size=12))
    fig.update_yaxes(gridcolor="#26313A", zerolinecolor=BORDER, linecolor=BORDER,
                     tickfont=dict(color=MUTED), title_font=dict(color=MUTED, size=12))
    fig.update_xaxes(tickfont_size=13)
    fig.update_yaxes(tickfont_size=13)
    for i, trace in enumerate(fig.data):
        color = TEAL if kind == "slots" and i == 1 else BLUE
        if kind != "impact":
            if hasattr(trace, "marker"):
                trace.marker.color = color
            if hasattr(trace, "line"):
                trace.line.color = color
            if hasattr(trace, "fill"):
                trace.fill = "none"
    if kind == "slots":
        fig.update_traces(hovertemplate="%{x} local<br>%{y} scheduled flights<extra>%{fullData.name}</extra>")
        fig.update_layout(bargap=.22, bargroupgap=.02, margin=dict(l=12, r=18, t=32, b=24))
    elif kind == "distribution":
        # Keep every existing bin and count; give category labels room to read.
        fig.update_xaxes(tickangle=-45, title_text="Signed delay (minutes); 15-minute bins with tails")
        fig.update_layout(margin=dict(l=12, r=18, t=16, b=100))
    elif kind == "errors":
        # A viewport change only: full histogram data remain available.
        fig.update_xaxes(range=[-60, 60], autorange=False)
        fig.update_layout(margin=dict(l=12, r=18, t=48, b=24), updatemenus=[dict(
            type="buttons", direction="right", showactive=False, x=0, y=1.17, xanchor="left", yanchor="top",
            bgcolor=PANEL, bordercolor=BORDER, font=dict(color=TEXT, size=12),
            buttons=[dict(label="Central errors", method="relayout", args=[{"xaxis.range": [-60, 60], "xaxis.autorange": False}]),
                     dict(label="Full range", method="relayout", args=[{"xaxis.autorange": True}])])])
    for shape in fig.layout.shapes or ():
        shape.line.color = AMBER if kind == "slots" else MUTED
        shape.line.width = 1.25
        if kind == "slots":
            shape.line.dash = "dash"
    if kind == "impact":
        fig.update_layout(margin=dict(l=12, r=58, t=38, b=20), bargap=.5)
        fig.update_annotations(font=dict(size=12, color=MUTED))
        # Separate the capacity-55 sensitivity row from the two capacity-40 rows.
        fig.add_shape(type="line", xref="paper", yref="paper", x0=0, x1=1, y0=1/3, y1=1/3,
                      line=dict(color=BORDER, width=1, dash="dot"))
