"""Build report figures from files already in the repository.

Every chart is drawn from saved results (MDX CSV exports, mining outputs) or from
project definitions (SQL schema, SSIS .dtsx precedence constraints). Screenshots
are cropped copies of the saved SSAS Browser evidence; no values are invented.
"""
from pathlib import Path
import re

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import pandas as pd
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / 'figures'
MDX = ROOT / '4_SSAS' / 'MDX' / 'results'
INK, MUTED, BLUE, ORANGE, GRID = '#1f2933', '#616e7c', '#2f6fb3', '#d9822b', '#e4e7eb'

plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10, 'axes.edgecolor': '#9aa5b1',
                     'axes.labelcolor': INK, 'xtick.color': INK, 'ytick.color': INK,
                     'axes.spines.top': False, 'axes.spines.right': False})


def save(fig, name):
    fig.savefig(OUT / name, dpi=200, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def box(ax, x, y, w, h, title, lines, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.02,rounding_size=0.08',
                                fc='white', ec=color, lw=1.6))
    ax.add_patch(FancyBboxPatch((x, y + h - 0.42), w, 0.42, boxstyle='round,pad=0.02,rounding_size=0.08',
                                fc=color, ec=color, lw=1.6))
    ax.text(x + w / 2, y + h - 0.21, title, ha='center', va='center', color='white', weight='bold', fontsize=9.5)
    for i, line in enumerate(lines):
        ax.text(x + 0.1, y + h - 0.68 - i * 0.27, line, ha='left', va='center', fontsize=7.6, color=INK)


def schema():
    fig, ax = plt.subplots(figsize=(11, 7.2))
    ax.set_xlim(0, 14); ax.set_ylim(0, 9.4); ax.axis('off')
    facts = {
        'FactSales': (1.0, 3.6, ['PK (OrderKey, OrderItemID)', 'FK DateKey, CustomerKey', 'FK ProductKey, SellerKey',
                                 'Quantity, Price, FreightValue', 'Grain: one order item']),
        'FactOrder': (5.5, 3.6, ['PK/FK OrderKey', 'FK DateKey, CustomerKey', 'ReviewScore, ReviewPresent',
                                 'DeliveryDays, DeliveredFlag', 'LateFlag, LateEligibleFlag', 'Grain: one order']),
        'FactPayment': (10.0, 3.6, ['PK (OrderKey, PaymentSequential)', 'FK DateKey, CustomerKey', 'FK PaymentKey',
                                    'PaymentValue, Installments', 'Grain: one payment row']),
    }
    for name, (x, y, lines) in facts.items():
        box(ax, x, y, 3.2, 2.2, name, lines, ORANGE)
    dims = {
        'DimDate': (0.2, 7.0, ['DateKey (YYYYMMDD)', 'Year, Quarter, Month', 'ISO weekday']),
        'DimCustomer': (3.7, 7.0, ['CustomerKey', 'CustomerUniqueID', 'City, State, Region']),
        'DimOrder': (7.2, 7.0, ['OrderKey', 'OrderID (bridge)']),
        'DimPayment': (10.7, 7.0, ['PaymentKey', 'PaymentType']),
        'DimProduct': (0.6, 0.5, ['ProductKey', 'Category (orig/English)', 'WeightG']),
        'DimSeller': (4.2, 0.5, ['SellerKey', 'City, State, Region']),
    }
    for name, (x, y, lines) in dims.items():
        box(ax, x, y, 3.0, 1.6, name, lines, BLUE)
    centers = {k: (v[0] + 1.6, v[1] + 1.1) for k, v in facts.items()}
    dcent = {k: (v[0] + 1.5, v[1] + (0 if v[1] > 5 else 1.6)) for k, v in dims.items()}
    links = [('DimDate', f) for f in facts] + [('DimCustomer', f) for f in facts] + [('DimOrder', f) for f in facts] + \
            [('DimPayment', 'FactPayment'), ('DimProduct', 'FactSales'), ('DimSeller', 'FactSales')]
    for d, f in links:
        fx, fy = centers[f]; dx, dy = dcent[d]
        fy = fy + 1.1 if dy > fy else fy - 1.1
        ax.plot([dx, fx], [dy, fy], color='#9aa5b1', lw=0.9, zorder=0)
    ax.text(7, 9.2, 'OlistDW fact constellation (from 3_SSIS/sql/01_warehouse.sql)', ha='center', fontsize=11,
            weight='bold', color=INK)
    save(fig, 'schema.png')


def ssis_flow():
    s = (ROOT / '3_SSIS/OlistETL/OlistNativeETL.dtsx').read_text(encoding='utf-8')
    edges = [(a.split('\\')[-1], b.split('\\')[-1])
             for a, b in re.findall(r'DTS:From="([^"]+)"[^>]*DTS:To="([^"]+)"', s)]
    nxt = dict(edges)
    start = (set(nxt) - set(nxt.values())).pop()
    order = [start]
    while order[-1] in nxt:
        order.append(nxt[order[-1]])
    fig, ax = plt.subplots(figsize=(11, 6.2))
    ax.axis('off'); ax.set_xlim(0, 3); ax.set_ylim(-1.0, 7.6)
    cols = [order[:9], order[9:10], order[10:]]
    titles = ['Stage 1: CSV to staging (Data Flows)', 'Stage 2: validate', 'Stage 3: dimensions and facts (Data Flows)']
    for c, (tasks, title) in enumerate(zip(cols, titles)):
        ax.text(c + 0.45, 7.35, title, ha='center', fontsize=9.5, weight='bold', color=INK)
        for i, t in enumerate(tasks):
            y = 6.7 - i * 0.85
            color = ORANGE if t.startswith(('Prepare', 'Validate')) else BLUE
            ax.add_patch(FancyBboxPatch((c + 0.05, y - 0.28), 0.8, 0.56, boxstyle='round,pad=0.01,rounding_size=0.05',
                                        fc='white', ec=color, lw=1.5))
            ax.text(c + 0.45, y, t.replace('Staging and ', 'Staging and\n'), ha='center', va='center', fontsize=8.6, color=INK)
            if i < len(tasks) - 1:
                ax.annotate('', (c + 0.45, y - 0.57), (c + 0.45, y - 0.29),
                            arrowprops=dict(arrowstyle='->', color=MUTED, lw=1.1))
    ax.annotate('', (1.05, 6.7), (0.85, 6.7 - 8 * 0.85), arrowprops=dict(arrowstyle='->', color=MUTED, lw=1.1,
                                                                        connectionstyle='arc3,rad=0.25'))
    ax.annotate('', (2.05, 6.7), (1.85, 6.7), arrowprops=dict(arrowstyle='->', color=MUTED, lw=1.1,
                                                                    connectionstyle='arc3,rad=-0.3'))
    ax.text(1.5, -0.85, 'Order of the 19 tasks follows the precedence constraints saved in OlistNativeETL.dtsx; '
            'the package runs inside one transaction.', ha='center', fontsize=8.5, color=MUTED)
    save(fig, 'ssis_flow.png')
    return order


def screenshots():
    for i in range(1, 11):
        img = Image.open(ROOT / f'4_SSAS/SSAS_Project/Q{i:02d} Browser Evidence.png')
        gray = img.convert('L')
        w, h = gray.size
        bottom = 700
        for y in range(700, 1170):
            if sum(1 for x in range(650, 1600, 3) if gray.getpixel((x, y)) < 110) > 4:
                bottom = y
        img.crop((350, 140, 1690, min(bottom + 40, 1175))).save(OUT / f'ssas_q{i:02d}.png')
    img = Image.open(ROOT / '4_SSAS/PowerBI/Q04 Desktop Evidence.png')
    img.save(OUT / 'powerbi_q04.png')


def read(q):
    return pd.read_csv(MDX / f'Q{q:02d}.csv', encoding='utf-8-sig')


def hbar(ax, labels, values, fmt, color=BLUE):
    ax.barh(range(len(values)), values, color=color, height=0.65)
    ax.set_yticks(range(len(values)), labels); ax.invert_yaxis()
    ax.xaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    for i, v in enumerate(values):
        ax.text(v, i, ' ' + fmt(v), va='center', fontsize=8, color=INK)


def charts():
    m = lambda v: f'{v / 1e6:.2f}M'
    k = lambda v: f'{v / 1e3:,.0f}K'
    # Q1
    d = read(1); q = d[d.Member0.astype(str).str.len() == 5]
    fig, ax = plt.subplots(figsize=(8, 3.2))
    lbl = [f'{str(x)[:4]} Q{str(x)[4]}' for x in q.Member0]
    ax.bar(lbl, q.Revenue / 1e6, color=BLUE); ax.set_ylabel('Revenue (BRL million)')
    ax2 = ax.twinx(); ax2.plot(lbl, q['Order Count'], color=ORANGE, marker='o'); ax2.set_ylabel('Orders')
    ax2.spines['right'].set_visible(True); ax.tick_params(axis='x', rotation=30)
    ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    save(fig, 'chart_q01.png')
    # Q2
    d = read(2); fig, ax = plt.subplots(figsize=(8, 3.4))
    hbar(ax, d.Member0, d.Revenue, m); ax.set_xlabel('Revenue (BRL)'); save(fig, 'chart_q02.png')
    # Q3
    d = read(3); fig, ax = plt.subplots(figsize=(8, 2.4))
    hbar(ax, d.Member0, d.Revenue, m); ax.set_xlabel('Revenue (BRL)'); save(fig, 'chart_q03.png')
    # Q4
    d = read(4); fig, ax = plt.subplots(figsize=(8, 2.2))
    hbar(ax, d.Member0, d['Payment Share'] * 100, lambda v: f'{v:.2f}%'); ax.set_xlabel('Share of payment amount (%)')
    save(fig, 'chart_q04.png')
    # Q5
    d = read(5); fig, ax = plt.subplots(figsize=(8, 3.0))
    ax.bar(d.Member0.str[5:], d.Revenue / 1e3, color=BLUE); ax.set_ylabel('Revenue (BRL thousand)')
    ax2 = ax.twinx(); g = d['MoM Growth'].where(d.Member0 != '2017-01') * 100
    ax2.plot(d.Member0.str[5:], g, color=ORANGE, marker='o'); ax2.set_ylabel('MoM growth (%)')
    ax2.axhline(0, color=MUTED, lw=0.6); ax2.spines['right'].set_visible(True); ax.set_xlabel('Month of 2017')
    ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    save(fig, 'chart_q05.png')
    # Q6
    d = read(6); fig, ax = plt.subplots(figsize=(8, 3.4))
    hbar(ax, d.Member0, d['Avg Review'], lambda v: f'{v:.3f}', ORANGE); ax.set_xlim(3, 4.3)
    ax.set_xlabel('Average order review score'); save(fig, 'chart_q06.png')
    # Q7
    d = read(7).sort_values('Late Rate', ascending=False); fig, ax = plt.subplots(figsize=(8, 5.2))
    ax.barh(d.Member0, d['Late Rate'] * 100, color=ORANGE, height=0.65); ax.invert_yaxis()
    ax.set_xlabel('Late rate (%)'); ax.xaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    ax2 = ax.twiny(); ax2.plot(d['Avg Delivery Days'], d.Member0, 'o', color=BLUE, ms=4)
    ax2.set_xlabel('Average delivery days (dots)', color=BLUE); ax2.spines['top'].set_visible(True)
    save(fig, 'chart_q07.png')
    # Q8
    d = read(8); fig, ax = plt.subplots(figsize=(8, 3.4))
    hbar(ax, [f'{s[:8]}… ({st})' for s, st in zip(d.Member0, d.Member1)], d.Revenue, k)
    ax.set_xlabel('Revenue (BRL)'); save(fig, 'chart_q08.png')
    # Q9
    d = read(9); p = d.pivot(index='Member1', columns='Member0', values='Freight Ratio') * 100
    fig, ax = plt.subplots(figsize=(8, 2.8)); x = range(len(p))
    ax.bar([i - 0.2 for i in x], p[2017], 0.4, label='Jan–Aug 2017', color=BLUE)
    ax.bar([i + 0.2 for i in x], p[2018], 0.4, label='Jan–Aug 2018', color=ORANGE)
    ax.set_xticks(list(x), p.index); ax.set_ylabel('Freight / revenue (%)'); ax.legend(frameon=False)
    ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True); save(fig, 'chart_q09.png')
    # Q10 heatmap
    d = read(10); p = d.pivot(index='Member1', columns='Member0', values='Payment Amount')
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    p = p[[c for c in days if c in p.columns]].loc[['credit_card', 'boleto', 'voucher', 'debit_card']]
    fig, ax = plt.subplots(figsize=(8, 2.4)); ax.imshow(p.values, cmap='Blues', aspect='auto')
    ax.set_xticks(range(p.shape[1]), [c[:3] for c in p.columns]); ax.set_yticks(range(p.shape[0]), p.index)
    for i in range(p.shape[0]):
        for j in range(p.shape[1]):
            v = p.values[i, j]
            ax.text(j, i, f'{v / 1e3:,.0f}K', ha='center', va='center', fontsize=7.5,
                    color='white' if v > p.values.max() * 0.5 else INK)
    for s in ax.spines.values(): s.set_visible(False)
    save(fig, 'chart_q10.png')


def mining():
    fi = pd.read_csv(ROOT / '5_DataMining/results/random_forest/feature_importance.csv').head(10)
    fig, ax = plt.subplots(figsize=(8, 3.2))
    hbar(ax, fi.feature.str.replace('numeric__', '').str.replace('category__', ''), fi.impurity_importance,
         lambda v: f'{v:.3f}')
    ax.set_xlabel('Impurity importance (training data)'); save(fig, 'rf_importance.png')
    pr = pd.read_csv(ROOT / '5_DataMining/results/kmeans_profiles.csv')
    fig, axes = plt.subplots(1, 3, figsize=(9, 2.6))
    for ax, col, title in zip(axes, ['recency', 'frequency', 'monetary'],
                              ['Mean recency (days)', 'Mean orders', 'Mean item spend (BRL)']):
        ax.bar(pr.cluster.astype(str), pr[col], color=[BLUE, ORANGE, '#3e8e62'])
        ax.set_title(title, fontsize=9.5); ax.set_xlabel('Cluster'); ax.yaxis.grid(True, color=GRID)
        ax.set_axisbelow(True)
    fig.tight_layout(); save(fig, 'kmeans_profiles.png')


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    schema(); print(ssis_flow()); screenshots(); charts(); mining()
