import React,{useEffect,useState} from 'react';
import {createRoot} from 'react-dom/client';
async function api(path,body){
  const res=await fetch('/api/'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await res.json();
  if(!res.ok)throw new Error(data.error||'Request failed');
  return data;
}
function App(){
  const [conf,C]=useState(null),[rows,R]=useState([]),[msg,M]=useState(''),[busy,B]=useState(false);
  useEffect(()=>{Promise.all([api('config'),api('records')]).then(([c,r])=>{C(c);R(r)}).catch(e=>M(e.message))},[]);
  async function submit(e,path){
    e.preventDefault();const form=e.currentTarget;B(true);
    try{await api(path,Object.fromEntries(new FormData(form)));form.reset();R(await api('records'));M('Saved.')}
    catch(err){M(err.message)}finally{B(false)}
  }
  return <main><header><span>DEFENSIVE DEVSECOPS LAB</span><h1>{conf?.title||'Industry register'}</h1><p>{conf?.description}</p><p className="scope">Synthetic data only</p><p id="message" role="status">{msg}</p></header>
    {conf&&<><section><h2>New record</h2><form onSubmit={e=>submit(e,'records')}>{conf.fields.map(f=><label key={f.name}>{f.label}<input name={f.name} type={f.type} required maxLength={100} placeholder={f.example}/></label>)}<button disabled={busy}>Add synthetic record</button></form></section>
    <section><h2>Review queue</h2>{!rows.length&&<p>No records yet.</p>}{rows.map(r=><article key={r.id}><h3>Record #{r.id} · {r.state}</h3><dl>{conf.fields.map(f=><React.Fragment key={f.name}><dt>{f.label}</dt><dd>{r.fields[f.name]}</dd></React.Fragment>)}</dl>{r.review&&<p>{r.review.reviewer} · {r.review.evidence}</p>}{r.state==='pending'&&<form onSubmit={e=>submit(e,'records/'+r.id+'/review')}><label>Reviewer<input name="reviewer" placeholder="reviewer-demo" required maxLength={48}/></label><label>Evidence<input name="evidence" required maxLength={100}/></label><label>Decision<select name="decision">{conf.decisions.map(d=><option key={d}>{d}</option>)}</select></label><button disabled={busy}>Record review</button></form>}</article>)}</section></>}
  </main>;
}
createRoot(document.getElementById('root')).render(<App/>);
