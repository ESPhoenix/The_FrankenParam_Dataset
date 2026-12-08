(async function(){
  const PAGE=50;
  const $=id=>document.getElementById(id);
  const label=s=>s.replace(/_/g," ").replace(/^./,c=>c.toUpperCase());
  let data;
  try{ data=await (await fetch("data/molecules.json")).json(); }
  catch(e){ $("count").textContent="Could not load the catalogue."; return; }
  const all=data.molecules, m=data.meta;
  const stat=(n,l)=>`<div class="stat"><b>${n}</b><span>${l}</span></div>`;
  const mb=all.reduce((a,x)=>a+(x.archive_mb||0),0);
  $("stats").innerHTML=stat(m.total.toLocaleString(),"molecules")+stat(m.complete.toLocaleString(),"complete")+stat((m.total-m.complete).toLocaleString(),"in progress")+stat((mb/1000).toFixed(0)+" GB","archived");
  $("gen").textContent="Catalogue generated "+m.generated+".";
  const fill=(id,key)=>{ [...new Set(all.map(x=>x[key]))].sort().forEach(v=>{ const o=document.createElement("option"); o.value=v; o.textContent=label(v); $(id).appendChild(o); }); };
  fill("origin","origin"); fill("family","family"); fill("size","size");
  const order={small:0,medium:1,large:2,monstrous:3};
  let sortKey="id", desc=false, page=0;
  function view(){
    const q=$("q").value.trim().toLowerCase();
    const f={origin:$("origin").value,family:$("family").value,size:$("size").value,status:$("status").value};
    let r=all.filter(x=>(!q||x.id.toLowerCase().includes(q))&&Object.keys(f).every(k=>!f[k]||x[k]===f[k]));
    r.sort((a,b)=>{
      let A=a[sortKey],B=b[sortKey];
      if(sortKey==="size"){A=order[A];B=order[B];}
      if(sortKey==="batch"){A=+A;B=+B;}
      if(A==null)return 1; if(B==null)return -1;
      return (A<B?-1:A>B?1:0)*(desc?-1:1);
    });
    const pages=Math.max(1,Math.ceil(r.length/PAGE)); page=Math.min(page,pages-1);
    $("count").textContent=r.length.toLocaleString()+" of "+all.length.toLocaleString()+" molecules";
    $("rows").innerHTML=r.slice(page*PAGE,page*PAGE+PAGE).map(x=>
      `<tr><td class="id">${x.id}</td><td>${label(x.origin)}</td><td>${label(x.family)}</td><td>${label(x.size)}</td><td>${x.batch}</td>`+
      `<td><span class="badge ${x.status}">${x.status==="complete"?"Complete":"In progress"}</span></td>`+
      `<td class="num">${x.archive_mb==null?"–":x.archive_mb.toLocaleString()}</td><td>${x.completed||"–"}</td></tr>`).join("");
    $("pager").innerHTML=`<button id="prev" ${page===0?"disabled":""}>Previous</button><span>Page ${page+1} of ${pages}</span><button id="next" ${page>=pages-1?"disabled":""}>Next</button>`;
    $("prev").onclick=()=>{page--;view();}; $("next").onclick=()=>{page++;view();};
    document.querySelectorAll("th").forEach(th=>{ th.classList.toggle("sorted",th.dataset.k===sortKey); th.classList.toggle("desc",th.dataset.k===sortKey&&desc); });
  }
  ["q","origin","family","size","status"].forEach(id=>$(id).addEventListener("input",()=>{page=0;view();}));
  document.querySelectorAll("th").forEach(th=>th.addEventListener("click",()=>{ const k=th.dataset.k; desc=(sortKey===k)?!desc:false; sortKey=k; page=0; view(); }));
  view();
})();
