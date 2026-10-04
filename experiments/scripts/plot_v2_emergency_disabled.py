#!/usr/bin/env python3
"""Export the single-cell diagnostic timeline as PNG and PDF."""
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'results/analysis/emergency-disabled-20261004'
RUN=ROOT/'results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/seed-101'
window=json.loads((RUN/'raw/measurement_window.json').read_text())
start,finish=window['started_at_unix'],window['finished_at_unix']
records=[json.loads(line) for line in (RUN/'raw/diagnostics/decisions.jsonl').read_text().splitlines()]
auth=[r for r in records if r['decision']['service']=='ts-auth' and start<=r['decision']['timestamp']<finish]
minutes=list(csv.DictReader((OUT/'minute_metrics.csv').open()))
fig,axes=plt.subplots(4,1,figsize=(10,10),sharex=True,layout='constrained')
for ax in axes:
    for a,b,users in ((0,150,1),(150,465,2),(465,750,3),(750,1200,4)):
        ax.axvspan(a/60,b/60,color='#74869c',alpha=.05 if users%2 else .12,lw=0)
    ax.grid(axis='y',alpha=.2)
    ax.spines[['top','right']].set_visible(False)
    ax.set_xlim(0,20)
for a,b,users in ((0,150,1),(150,465,2),(465,750,3),(750,1200,4)):
    axes[0].text((a+b)/120,1.03,f'{users} user'+('s' if users>1 else ''),transform=axes[0].get_xaxis_transform(),ha='center',fontsize=9)
valid=[r for r in auth if r['decision']['observed_state'].get('demand_rps') is not None]
axes[0].plot([(r['decision']['timestamp']-start)/60 for r in valid],
             [r['decision']['observed_state']['demand_rps'] for r in valid],color='#172f4f',label='Observed 90 s request rate')
forecast=[r for r in auth if '60' in r['decision']['forecast_quantiles_by_horizon'] and r['decision']['timestamp']+60<finish]
x=[(r['decision']['timestamp']+60-start)/60 for r in forecast]
axes[0].plot(x,[r['decision']['forecast_quantiles_by_horizon']['60']['q50'] for r in forecast],color='#d56b1f',label='60 s q50 forecast at target time')
axes[0].plot(x,[r['decision']['forecast_quantiles_by_horizon']['60']['q90'] for r in forecast],color='#d56b1f',ls=':',label='60 s q90 forecast at target time')
axes[0].set_ylabel('Auth requests / s')
axes[0].legend(fontsize=8,loc='upper left',ncols=3)
for kind,style in (('desired','-'),('ready','--')):
    axes[1].step([(r['decision']['timestamp']-start)/60 for r in auth],
                 [sum(r['decision']['replicas_by_cluster'][kind].values()) for r in auth],where='post',ls=style,label=f'Auth {kind}',color='#286b52' if kind=='desired' else '#6f4599')
axes[1].set_ylabel('Auth replicas')
axes[1].legend(fontsize=8,loc='upper left',ncols=2)
colors={'HeadLight-v2 emergency-disabled':'#c45b23','HeadLight-v2':'#293d72','HPA':'#3c8069','KEDA':'#8261a5'}
for controller,color in colors.items():
    rows=[r for r in minutes if r['controller']==controller]
    label=controller.replace('HeadLight-v2 emergency-disabled','Emergency disabled (Oct 4)').replace('HeadLight-v2','Hybrid (Sep 28)')
    x=[(float(r['start_seconds'])+30)/60 for r in rows]
    axes[2].plot(x,[float(r['p95_ms']) for r in rows],color=color,label=label,lw=1.5)
    axes[3].plot(x,[int(r['slow_requests']) for r in rows],color=color,lw=1.5)
axes[2].set_ylabel('Minute p95 (ms)')
axes[2].legend(fontsize=8,loc='upper left',ncols=2)
axes[3].set_ylabel('Requests > 1 s\nper minute')
axes[3].set_xlabel('Minutes since measurement start')
fig.suptitle('Seed 101, C=4: emergency-disabled diagnostics and historical comparison',fontsize=12)
fig.savefig(OUT/'diagnostic-timeline.png',dpi=180)
fig.savefig(OUT/'diagnostic-timeline.pdf')
plt.close(fig)
print(OUT/'diagnostic-timeline.png')
