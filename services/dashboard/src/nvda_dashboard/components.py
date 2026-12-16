from html import escape
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from nvda_dashboard.formatting import numeric

GREEN='#76B900';BLUE='#38BDF8';RED='#F43F5E';MUTED='#94A3B8'

def theme():
    st.markdown('''<style>
    /* One top-level Streamlit container hook; no nested/generated selectors. */
    .stMainBlockContainer {padding-top:4rem;padding-bottom:2rem;padding-left:2rem;padding-right:2rem;}
    .nvda-eyebrow {color:#76B900;font-size:.74rem;letter-spacing:.16em;font-weight:700;margin-bottom:.3rem;}
    .nvda-title {font-size:2rem;font-weight:700;letter-spacing:-.04em;margin:0;color:#F8FAFC;}
    .nvda-subtitle {color:#94A3B8;font-size:.91rem;margin:.25rem 0 .65rem;}
    .nvda-card {background:#172033;border:1px solid #273449;border-radius:12px;padding:.75rem 1rem;min-height:94px;margin-bottom:.2rem;}
    .nvda-label {font-size:.77rem;color:#94A3B8;line-height:1.5;}
    .nvda-value {font-size:1.65rem;letter-spacing:-.035em;font-weight:650;line-height:1.6;}
    .nvda-note {font-size:.72rem;color:#94A3B8;}
    .nvda-brand {font-size:1.2rem;font-weight:750;color:#F8FAFC;margin-bottom:.2rem;}
    .nvda-pill {display:inline-block;font-size:.73rem;padding:.2rem .55rem;border:1px solid #273449;border-radius:6px;color:#76B900;margin:.35rem 0 .7rem;}
    </style>''',unsafe_allow_html=True)

def header(title,subtitle):
    st.markdown(f'<div class="nvda-eyebrow">NVDA INTELLIGENCE</div><div class="nvda-title" role="heading" aria-level="1">{escape(title)}</div><p class="nvda-subtitle">{escape(subtitle)}</p>',unsafe_allow_html=True)

def cards(items):
    for col,item in zip(st.columns(len(items)),items):
        label,value,note,*rest=item;tone=rest[0] if rest else None
        color='#22C55E' if numeric(tone) and tone>0 else RED if numeric(tone) and tone<0 else '#F8FAFC'
        col.markdown(f'<div class="nvda-card"><div class="nvda-label">{escape(label)}</div><div class="nvda-value" style="color:{color}">{escape(str(value))}</div><div class="nvda-note">{escape(note)}</div></div>',unsafe_allow_html=True)

def chart(fig,height=380):
    fig.update_layout(template='plotly_dark',height=height,paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
        font=dict(color='#94A3B8',size=11),margin=dict(l=12,r=12,t=25,b=15),hovermode='x unified',
        legend=dict(orientation='h',y=1.08,x=0),colorway=[GREEN,BLUE,RED,'#A78BFA'])
    fig.update_xaxes(showgrid=False,zeroline=False)
    fig.update_yaxes(gridcolor='#273449',zeroline=False)
    st.plotly_chart(fig,width='stretch',config={'displaylogo':False,'responsive':True})

def price_chart(frame,mode='line',averages=(),events=None,marker=None,height=460):
    fig=make_subplots(rows=2,cols=1,shared_xaxes=True,vertical_spacing=.04,row_heights=[.77,.23])
    if mode=='candlestick':fig.add_trace(go.Candlestick(x=frame.session,open=frame.open,high=frame.high,low=frame.low,close=frame.close,name='Observed OHLC',increasing_line_color='#22C55E',decreasing_line_color=RED),row=1,col=1)
    else:
        fig.add_trace(go.Scatter(x=frame.session,y=frame.adjusted_close,name='Adjusted close',line=dict(color=GREEN,width=2),fill='tozeroy',fillcolor='rgba(118,185,0,.07)'),row=1,col=1)
        for period in averages:
            fig.add_trace(go.Scatter(x=frame.session,y=frame[f'sma{period}_adjusted'],name=f'SMA{period} · adjusted',line=dict(width=1.4)),row=1,col=1)
    fig.add_trace(go.Bar(x=frame.session,y=frame.volume,name='Volume',marker_color='#334155'),row=2,col=1)
    if events and mode!='candlestick':
        prices=dict(zip(frame.session,frame.adjusted_close));points=[e for e in events if e.get('anchor_session') in prices]
        if points:fig.add_trace(go.Scatter(x=[e['anchor_session'] for e in points],y=[prices[e['anchor_session']] for e in points],mode='markers',marker=dict(color=BLUE,size=7,symbol='diamond'),text=[e.get('event_title') or e['event_type'] for e in points],hovertemplate='%{text}<extra>Corporate event</extra>',name='Corporate events'),row=1,col=1)
    if marker:fig.add_vline(x=marker,line_color=BLUE,line_dash='dash',row=1,col=1)
    fig.update_layout(xaxis_rangeslider_visible=False)
    fig.update_yaxes(title_text='USD',row=1,col=1);fig.update_yaxes(title_text='Shares',row=2,col=1)
    chart(fig,height)


def compact_stats(items):
    for col,(label,value) in zip(st.columns(len(items)),items):
        col.markdown(f'<div class="nvda-label">{escape(label)}</div><div style="font-size:1.25rem;font-weight:650;color:#F8FAFC;padding-bottom:.4rem">{escape(str(value))}</div>',unsafe_allow_html=True)
