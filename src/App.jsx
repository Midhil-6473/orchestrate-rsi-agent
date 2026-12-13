import React, { useEffect, useMemo, useState } from 'react';

const fmt = n => '$' + n.toLocaleString();
const fallbackMetrics = { cases:500, campaigns:30, funded:489, held:11, allocated:63345, budget:70136, unallocated:6791, evaluatorPass:500, f1Before:0.924, f1After:1, errorBefore:9.7, errorAfter:0, comparisons:185, creative:286, rsiCombinations:432 };

function Spark({ points, color = 'var(--sage)' }) {
  const max = Math.max(...points), min = Math.min(...points);
  const pts = points.map((p,i)=>`${i/(points.length-1)*96+2},${30-((p-min)/((max-min)||1))*24}`).join(' ');
  return <svg viewBox="0 0 100 34" className="w-full h-9 mt-2"><polyline points={pts} fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round"/><circle cx="98" cy={pts.split(' ').at(-1).split(',')[1]} r="3" fill={color}/></svg>;
}
function Donut({ value, total, label, sub }) {
  const r=52, c=2*Math.PI*r, frac=value/total;
  return <div className="flex items-center gap-5">
    <svg width="132" height="132" viewBox="0 0 132 132" className="floaty">
      <circle cx="66" cy="66" r={r} fill="none" stroke="var(--card2)" strokeWidth="15"/>
      <circle cx="66" cy="66" r={r} fill="none" stroke="var(--sage)" strokeWidth="15" strokeLinecap="round"
        strokeDasharray={`${c*frac} ${c}`} transform="rotate(-90 66 66)"/>
      <text x="66" y="63" textAnchor="middle" fontSize="22" fontWeight="800" fill="var(--text)">{Math.round(frac*100)}%</text>
      <text x="66" y="82" textAnchor="middle" fontSize="10" fill="var(--muted)">allocated</text>
    </svg>
    <div><div className="display text-2xl font-bold">{label}</div><div className="text-sm mt-1" style={{color:'var(--muted)'}}>{sub}</div></div>
  </div>;
}
function Curve() {
  return <svg viewBox="0 0 320 120" className="w-full">
    <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="var(--sage)" stopOpacity=".35"/><stop offset="1" stopColor="var(--sage)" stopOpacity="0"/></linearGradient></defs>
    {[25,55,85].map(y=><line key={y} x1="8" x2="312" y1={y} y2={y} stroke="var(--border)" strokeDasharray="3 5"/>)}
    <path d="M12,92 C90,88 150,58 215,34 C260,18 292,14 308,12 L308,112 L12,112 Z" fill="url(#g)"/>
    <path d="M12,92 C90,88 150,58 215,34 C260,18 292,14 308,12" fill="none" stroke="var(--sage)" strokeWidth="3.5" strokeLinecap="round"/>
    <circle cx="12" cy="92" r="5" fill="var(--amber)"/><circle cx="308" cy="12" r="6" fill="var(--sage)"/>
    <text x="10" y="80" fontSize="12" fontWeight="700" fill="var(--amber)">0.924</text>
    <text x="272" y="34" fontSize="13" fontWeight="800" fill="var(--sage)">1.000</text>
  </svg>;
}
function FlowArt() {
  return <svg viewBox="0 0 220 120" className="w-full max-w-[240px] floaty" aria-hidden="true">
    {[[28,60],[92,26],[92,94],[162,42],[162,84],[202,63]].map(([x,y],i)=><circle key={i} cx={x} cy={y} r={i===0?11:8} fill={i%2?'var(--amber)':'var(--sage)'} opacity=".9"/>)}
    {['M39,54 L84,30','M39,66 L84,90','M100,28 L154,40','M100,92 L154,86','M170,46 L194,58','M170,80 L194,68'].map((d,i)=><path key={i} d={d} stroke="var(--sage)" strokeWidth="2" fill="none" opacity=".55"/>)}
  </svg>;
}

export default function App() {
  const [dark, setDark] = useState(() => localStorage.getItem('theme') === 'dark');
  const [view, setView] = useState('Dashboard');
  const [m, setM] = useState(fallbackMetrics);
  const [cases, setCases] = useState([]);
  const [guardrails, setGuardrails] = useState([]);
  const [q, setQ] = useState(''); const [status, setStatus] = useState('');
  const [selected, setSelected] = useState(null);
  const [runMsg, setRunMsg] = useState('');
  useEffect(() => { document.documentElement.classList.toggle('dark', dark); localStorage.setItem('theme', dark ? 'dark' : 'light'); }, [dark]);
  useEffect(() => {
    fetch('/api/metrics').then(r=>r.json()).then(setM).catch(()=>{});
    fetch('/api/guardrails').then(r=>r.json()).then(setGuardrails).catch(()=>{});
  }, []);
  useEffect(() => {
    fetch(`/api/cases?q=${encodeURIComponent(q)}&status=${status}`).then(r=>r.json()).then(setCases).catch(()=>setCases([]));
  }, [q, status]);
  const run = async () => { const r = await fetch('/api/run',{method:'POST'}); const d = await r.json(); setRunMsg(d.message); };
  const nav = [['Dashboard','◈'],['Cases','▦'],['RSI Loop','↻'],['Guardrails','⛨'],['Evaluator','✓']];

  const kpis = [
    ['Scored cases', m.cases, `${m.campaigns} campaigns`, [420,455,470,492,500]],
    ['Funded / Held', `${m.funded} / ${m.held}`, 'unsupported spend held', [430,452,468,481,489]],
    ['Evaluator', `${m.evaluatorPass}/500 PASS`, 'one verdict per case', [470,482,491,497,500]],
    ['Creative recs', m.creative, `${m.comparisons} comparisons`, [22,90,160,230,286]],
  ];

  return <div className="min-h-screen relative">
    <aside className="fixed left-0 top-0 bottom-0 w-[232px] p-5 hidden md:flex flex-col gap-2" style={{borderRight:'1px solid var(--border)',background:'var(--card)'}}>
      <div className="flex items-center gap-3 px-2 py-2">
        <div className="node" style={{width:44,height:44,borderRadius:14,fontSize:20}}>↻</div>
        <div><div className="display font-bold leading-tight">Orchestrate<br/>RSI Agent</div><div className="text-xs" style={{color:'var(--muted)'}}>allocation control room</div></div>
      </div>
      <div className="mt-4 space-y-1">{nav.map(([n,icon])=>
        <button key={n} className={`navbtn ${view===n?'active':''}`} onClick={()=>setView(n)}><span>{icon}</span>{n}</button>)}
      </div>
      <div className="mt-auto card p-4 text-xs leading-relaxed" style={{color:'var(--muted)'}}>
        <b style={{color:'var(--text)'}}>Python + SQLite</b><br/>deterministic · $0 run cost<br/>no model calls
      </div>
    </aside>

    <main className="md:ml-[232px] px-5 md:px-9 py-6 max-w-[1240px] mx-auto relative">
      <header className="flex flex-wrap items-center gap-3 mb-6">
        <div className="mr-auto">
          <h1 className="display text-3xl md:text-4xl font-bold">{view}</h1>
          <p className="text-sm" style={{color:'var(--muted)'}}>Goal-based campaign allocation · evaluator-driven Recursive Self-Improvement</p>
        </div>
        <input placeholder="Search demo cases…" value={q} onChange={e=>{setQ(e.target.value); setView('Cases');}} className="w-52"/>
        <button className="toggle" aria-label="Toggle dark mode" title="Toggle theme" onClick={()=>setDark(!dark)}><span>{dark?'☾':'☀'}</span></button>
        <button onClick={run} className="px-5 py-2.5 rounded-xl font-bold text-white shadow" style={{background:'linear-gradient(120deg,var(--sage),var(--sage2))'}}>▶ Run Agent</button>
      </header>
      <nav className="flex md:hidden gap-2 mb-5 overflow-x-auto">{nav.map(([n])=><button key={n} className={`navbtn ${view===n?'active':''}`} style={{width:'auto',whiteSpace:'nowrap'}} onClick={()=>setView(n)}>{n}</button>)}</nav>
      {runMsg && <div className="card p-4 mb-5 text-sm" style={{borderLeft:'5px solid var(--amber)'}}><b>Demo run:</b> {runMsg}</div>}

      {view==='Dashboard' && <>
        <section className="hero p-6 md:p-8 mb-6 grid lg:grid-cols-[1.25fr_.9fr_.7fr] gap-7 items-center">
          <div>
            <span className="chip chip-funded">RSI improvement story</span>
            <div className="display text-5xl md:text-6xl font-bold mt-3">F1 0.924 <span style={{color:'var(--sage)'}}>→</span> 1.000</div>
            <p className="mt-2 text-sm max-w-md" style={{color:'var(--muted)'}}>All 37 worked sample placements reproduced exactly. Unallocated-budget error fell <b>$9.7 → $0.0</b> per case after fixing double-counted cumulative scope caps.</p>
          </div>
          <Curve/><div className="hidden lg:block"><FlowArt/><p className="text-xs text-center" style={{color:'var(--muted)'}}>budget → placements → evidence</p></div>
        </section>

        <section className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
          {kpis.map(([label,value,sub,pts])=><div key={label} className="card lift p-5">
            <div className="text-xs font-bold uppercase tracking-wider" style={{color:'var(--muted)'}}>{label}</div>
            <div className="display text-3xl font-bold mt-1">{value}</div>
            <div className="text-sm" style={{color:'var(--muted)'}}>{sub}</div><Spark points={pts}/>
          </div>)}
        </section>

        <section className="grid lg:grid-cols-2 gap-4 mb-6">
          <div className="card lift p-6"><h3 className="display text-xl font-bold mb-4">Budget allocation</h3>
            <Donut value={m.allocated} total={m.budget} label={`${fmt(m.allocated)} allocated`} sub={`of ${fmt(m.budget)} total · ${fmt(m.unallocated)} left unallocated where evidence was unsupported`}/>
          </div>
          <div className="card lift p-6"><h3 className="display text-xl font-bold mb-5">Funded vs held</h3>
            {[['Funded',m.funded,'var(--sage)'],['Held (fully unallocated)',m.held,'var(--amber)']].map(([l,v])=><div key={l} className="mb-5">
              <div className="flex justify-between text-sm font-semibold mb-2"><span>{l}</span><span className="mono">{v} cases</span></div>
              <div className="bar"><div style={{width:`${Math.max(v/m.cases*100,2)}%`,background:l==='Funded'?'linear-gradient(90deg,var(--sage),var(--sage2))':'var(--amber)'}}/></div>
            </div>)}
            <p className="text-sm" style={{color:'var(--muted)'}}>Held is a feature: unsupported spend stays unspent, with the missing evidence named.</p>
          </div>
        </section>
        <CaseTable cases={cases.slice(0,6)} onSelect={setSelected} title="Recent demo cases"/>
      </>}

      {view==='Cases' && <>
        <div className="flex flex-wrap gap-3 mb-4 items-center">
          <span className="chip chip-held">Demo / sample rows — real dataset not included</span>
          <select value={status} onChange={e=>setStatus(e.target.value)}><option value="">All statuses</option><option>Funded</option><option>Held</option></select>
          <span className="text-sm" style={{color:'var(--muted)'}}>{cases.length} shown</span>
        </div>
        <div className="grid xl:grid-cols-[1.5fr_1fr] gap-4 items-start">
          <CaseTable cases={cases} onSelect={setSelected} title="Cases (demo schema)"/>
          {selected ? <CaseDetail c={selected}/> : <div className="card p-6 text-sm" style={{color:'var(--muted)'}}>Select a case row to see allocations by <span className="mono">ad_id + scope_id + amount_usd</span>, guardrail, evidence refs and rationale.</div>}
        </div>
      </>}

      {view==='RSI Loop' && <>
        <section className="hero p-6 md:p-8 mb-6">
          <h2 className="display text-3xl font-bold">Recursive Self-Improvement loop</h2>
          <p className="text-sm mt-1 mb-7" style={{color:'var(--muted)'}}>Policy parameters only — hard constraints stay outside the loop. {m.rsiCombinations} combinations searched, keep-best with rollback.</p>
          <div className="flex flex-wrap items-center gap-2 md:gap-3">
            {[['Generate','✦'],['Evaluate','✓'],['Diagnose','⌕'],['Tune','⚙'],['Regenerate','↻']].map(([n,icon],i)=><React.Fragment key={n}>
              <div className="text-center"><div className="node mx-auto">{icon}</div><div className="font-bold text-sm mt-2">{n}</div></div>
              {i<4 && <div className="flex-1 min-w-[28px] h-1 rounded-full mb-7" style={{background:'linear-gradient(90deg,var(--sage),var(--amber))'}}/>}
            </React.Fragment>)}
          </div>
        </section>
        <section className="grid md:grid-cols-3 gap-4">
          {[['Sample F1','0.924 → 1.000',[0.924,0.95,0.978,1]],['Unallocated error','$9.7 → $0.0',[9.7,6,3,0]],['Grid searched','432 combos',[81,180,320,432]]].map(([l,v,pts])=>
            <div key={l} className="card lift p-6"><div className="text-xs font-bold uppercase tracking-wider" style={{color:'var(--muted)'}}>{l}</div>
            <div className="display text-3xl font-bold mt-1">{v}</div><Spark points={pts}/></div>)}
        </section>
        <div className="card p-6 mt-4"><h3 className="display text-xl font-bold mb-2">Keep-best / rollback</h3>
          <p className="text-sm" style={{color:'var(--muted)'}}>A tuned policy is kept only if evaluator + sample score improves; otherwise the loop rolls back to the best checkpoint. Every iteration is logged, so self-improvement stays auditable. Tunable: guardrail margin, minimum outcomes, concentration cap, max placements, shrinkage prior, exploration weight.</p></div>
      </>}

      {view==='Guardrails' && <section className="grid lg:grid-cols-[.85fr_1.4fr] gap-5 items-start">
        <div className="hero p-7 text-center">
          <svg viewBox="0 0 200 220" className="w-52 mx-auto floaty">
            {[0,1,2,3,4].map(i=><path key={i} d={`M100 ${14+i*17} L${172-i*13} ${42+i*14} V${112-i*4} C${172-i*13} ${162-i*9} 138 ${188-i*11} 100 ${204-i*13} C62 ${188-i*11} ${28+i*13} ${162-i*9} ${28+i*13} ${112-i*4} V${42+i*14} Z`}
              fill={i%2?'var(--amber)':'var(--sage)'} opacity={0.16+i*0.16} stroke={i%2?'var(--amber)':'var(--sage)'} strokeWidth="2"/>)}
            <text x="100" y="118" textAnchor="middle" fontSize="30" fill="var(--sage)" fontWeight="800">✓</text>
          </svg>
          <div className="display text-2xl font-bold mt-2">Five layers, one shield</div>
          <p className="text-sm mt-1" style={{color:'var(--muted)'}}>If one layer misses something, the next catches it.</p>
        </div>
        <div className="space-y-3">{guardrails.map((g,i)=><div key={g.name} className="card lift p-5 flex gap-4">
          <div className="node" style={{width:42,height:42,borderRadius:13,fontSize:16,flex:'none'}}>{i+1}</div>
          <div><div className="font-bold flex flex-wrap gap-2 items-center">{g.name}<span className="chip chip-pass">500/500 compliant</span></div>
          <p className="text-sm mt-1" style={{color:'var(--muted)'}}>{g.desc}</p></div></div>)}
        </div>
      </section>}

      {view==='Evaluator' && <>
        <section className="hero p-7 mb-5 flex flex-wrap gap-6 items-center">
          <div className="display text-6xl font-bold">500<span style={{color:'var(--sage)'}}>/500</span></div>
          <div><div className="display text-2xl font-bold">Evaluator PASS</div>
          <p className="text-sm" style={{color:'var(--muted)'}}>Deterministic checks over every output row — one verdict per case.</p></div>
          <span className="chip chip-pass text-sm ml-auto">✓ all checks green</span>
        </section>
        <section className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {['Coverage — all 500 cases present','JSON schema validity','Budget reconciliation','Scope eligibility & caps','Secondary-limit confirmation','as_of leakage — no future data','Evidence & rationale presence','Ad spend / fulfillment limits','Packaging validation'].map(c=>
            <div key={c} className="card lift p-5 flex items-center gap-3"><span className="chip chip-pass">✓ PASS</span><span className="font-semibold text-sm">{c}</span></div>)}
        </section>
      </>}

      <footer className="text-xs mt-10 pb-4 flex flex-wrap gap-2" style={{color:'var(--muted)'}}>
        <span>Headline metrics are the real recorded results.</span><span>·</span>
        <span>Case rows are labelled demo/sample data in the real schema.</span><span>·</span>
        <span>Dataset/output.csv not included.</span>
      </footer>
    </main>
  </div>;
}

function CaseTable({ cases, onSelect, title }) {
  return <section className="card overflow-hidden">
    <div className="p-5 pb-2 flex items-center gap-3"><h3 className="display text-xl font-bold">{title}</h3><span className="chip chip-held">demo rows</span></div>
    <div className="overflow-x-auto"><table>
      <thead><tr><th>Case</th><th>Status</th><th>Objective</th><th>Budget</th><th>Allocated</th><th>Unallocated</th></tr></thead>
      <tbody>{cases.map(c=><tr key={c.case_id} className="rowhover" onClick={()=>onSelect(c)}>
        <td className="mono text-[13px]">{c.case_id}</td>
        <td><span className={`chip ${c.status==='Funded'?'chip-funded':'chip-held'}`}>{c.status}</span></td>
        <td>{c.objective}</td><td className="mono">{fmt(c.budget_usd)}</td><td className="mono">{fmt(c.allocated_usd)}</td><td className="mono">{fmt(c.unallocated_budget_usd)}</td>
      </tr>)}</tbody>
    </table></div>
    {!cases.length && <p className="p-5 text-sm" style={{color:'var(--muted)'}}>No demo cases match. Is the backend running on port 5000?</p>}
  </section>;
}
function CaseDetail({ c }) {
  return <section className="card drawer p-6">
    <div className="flex gap-2 items-center flex-wrap"><h3 className="display text-2xl font-bold mono">{c.case_id}</h3>
      <span className={`chip ${c.status==='Funded'?'chip-funded':'chip-held'}`}>{c.status}</span><span className="chip chip-held">sample</span></div>
    <p className="text-sm mt-3">{c.question}</p>
    <dl className="grid grid-cols-2 gap-3 text-sm mt-4">
      {[['Campaign',c.campaign_id],['as_of',c.as_of],['Objective',c.objective],['Success event',c.success_event],['Budget',fmt(c.budget_usd)],['Unallocated',fmt(c.unallocated_budget_usd)]].map(([k,v])=>
        <div key={k} className="rounded-xl p-3" style={{background:'var(--card2)'}}><dt className="text-xs font-bold uppercase" style={{color:'var(--muted)'}}>{k}</dt><dd className="mono text-[13px] mt-1 break-all">{v}</dd></div>)}
    </dl>
    <div className="mt-4 rounded-xl p-4" style={{background:'var(--amberbg)'}}><b className="text-sm">Secondary guardrail</b><div className="text-sm mono mt-1">{c.secondary_guardrail}</div></div>
    <h4 className="font-bold mt-5 mb-2">Allocations</h4>
    {c.allocations.length ? <table><thead><tr><th>ad_id</th><th>scope_id</th><th>amount_usd</th></tr></thead>
      <tbody>{c.allocations.map(a=><tr key={a.ad_id}><td className="mono text-[13px]">{a.ad_id}</td><td className="mono text-[13px]">{a.scope_id}</td><td className="mono">{fmt(a.amount_usd)}</td></tr>)}</tbody></table>
      : <p className="text-sm" style={{color:'var(--muted)'}}>No allocations — held.</p>}
    <h4 className="font-bold mt-5 mb-1">Evidence refs</h4>
    <p className="mono text-[13px]">{c.evidence_refs.join(', ') || 'none confirmed by as_of'}</p>
    <h4 className="font-bold mt-4 mb-1">Rationale</h4><p className="text-sm" style={{color:'var(--muted)'}}>{c.rationale}</p>
  </section>;
}
