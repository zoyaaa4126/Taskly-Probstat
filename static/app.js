let dashboard = null, tasks = [];
const $ = id => document.getElementById(id);
const statusNames = ["Belum Dikerjakan","Sedang Dikerjakan","Selesai"];
const fmt = value => new Date(value+"T00:00:00").toLocaleDateString("id-ID",{day:"numeric",month:"short",year:"numeric"});
const esc = s => String(s ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const priorityClass = p => p==="Tinggi"?"high":p==="Sedang"?"medium":"low";
const statusClass = s => Number(s)===2?"done":Number(s)===1?"doing":"todo";
function toast(msg){$("toast").textContent=msg;$("toast").classList.add("show");setTimeout(()=>$("toast").classList.remove("show"),2500)}
async function api(url,options={}){const r=await fetch(url,{headers:{"Content-Type":"application/json"},...options});const data=await r.json();if(!r.ok)throw new Error(data.error||"Terjadi kesalahan");return data}
async function load(){try{dashboard=await api("/api/dashboard");tasks=dashboard.tasks;renderAll();}catch(e){toast(e.message)}}
function renderAll(){renderDashboard();renderTasks();renderPriority();renderStats();renderHistory();}
function renderDashboard(){
 const d=dashboard;$("totalCount").textContent=d.total;$("doneCount").textContent=d.done;$("highCount").textContent=d.high;$("soonCount").textContent=d.soon;$("percent").textContent=d.percent+"%";
 const p=d.percent, done=d.done, doing=d.in_progress, todo=d.todo;
 $("donut").style.background=`conic-gradient(#54bfc0 0 ${done/(d.total||1)*100}%,#7566dc ${done/(d.total||1)*100}% ${(done+doing)/(d.total||1)*100}%,#ffd66b ${(done+doing)/(d.total||1)*100}% 100%)`;
 $("progressLegend").innerHTML=[["Selesai",done,"#54bfc0"],["Sedang dikerjakan",doing,"#7566dc"],["Belum dikerjakan",todo,"#ffd66b"]].map(x=>`<div class="legend-row"><i class="legend-dot" style="background:${x[2]}"></i>${x[0]}<b>${x[1]}</b></div>`).join("");
 $("priorityPreview").innerHTML=d.priorities.slice(0,5).map(t=>`<div class="priority-row"><button class="check-task" title="Tandai selesai" onclick="markDone(${t.id})">✓</button><div class="task-main"><b>${esc(t.nama)}</b><small>${esc(t.mata_kuliah)} · Deadline ${fmt(t.deadline)}</small></div><span class="pill ${statusClass(t.status)}">${statusNames[t.status]}</span><span class="pill ${priorityClass(t.kategori)}">${t.kategori}</span></div>`).join("")||'<p class="empty">Belum ada tugas aktif.</p>';
 $("upcomingList").innerHTML=d.upcoming.map(t=>`<div class="upcoming-item"><span class="calendar-icon">▦</span><div><b>${esc(t.nama)}</b><small>${Math.max(0,t.sisa_hari)} hari lagi · ${fmt(t.deadline)}</small></div></div>`).join("")||'<p class="empty">Tidak ada deadline mendatang.</p>';
 const now=new Date();const days=["Min","Sen","Sel","Rab","Kam","Jum","Sab"];let strip="";for(let i=0;i<7;i++){let dt=new Date(now);dt.setDate(now.getDate()+i);strip+=`<div class="day-chip ${i===0?"selected":""}">${days[dt.getDay()]}<b>${dt.getDate()}</b></div>`}$("weekStrip").innerHTML=strip;
}
function renderTasks(){
 const q=($("searchInput")?.value||"").toLowerCase(),s=$("statusFilter")?.value??"";
 $("taskTable").innerHTML=tasks.filter(t=>(!q||(t.nama+" "+t.mata_kuliah).toLowerCase().includes(q))&&(s===""||String(t.status)===s)).map(t=>{
  const p=dashboard.priorities.find(x=>x.id===t.id)?.kategori||"—";
  return `<tr><td><b>${esc(t.nama)}</b></td><td>${esc(t.mata_kuliah)}</td><td>${fmt(t.deadline)}</td><td>${t.kesulitan}/5</td><td>${p==="—"?"—":`<span class="pill ${priorityClass(p)}">${p}</span>`}</td><td><span class="pill ${statusClass(t.status)}">${statusNames[t.status]}</span></td><td><button class="table-action" onclick="editTask(${t.id})">Ubah</button><button class="table-action delete" onclick="deleteTask(${t.id})">Hapus</button></td></tr>`
 }).join("")||'<tr><td colspan="7">Tidak ada tugas yang cocok.</td></tr>';
 $("allCount").textContent=tasks.length;$("todoCount").textContent=tasks.filter(t=>+t.status===0).length;$("progressCount").textContent=tasks.filter(t=>+t.status===1).length;$("doneCount2").textContent=tasks.filter(t=>+t.status===2).length;
}
function renderPriority(){let list=[...dashboard.priorities];if($("sortPriority")?.value==="deadline")list.sort((a,b)=>a.deadline.localeCompare(b.deadline));$("priorityFull").innerHTML=list.map((t,i)=>`<article class="priority-card"><span class="rank">${i+1}</span><div class="priority-detail"><b>${esc(t.nama)}</b><p>${esc(t.mata_kuliah)} · ${fmt(t.deadline)} · ${t.sisa_hari} hari lagi · Kesulitan ${t.kesulitan}/5</p><span class="pill ${priorityClass(t.kategori)}">${t.kategori}</span></div><div class="score">${t.skor}<small>/100</small></div></article>`).join("")||'<article class="panel">Semua tugas sudah selesai.</article>'}
function renderStats(){let active=dashboard.priorities;$("statsTotal").textContent=tasks.length;$("completionRate").textContent=dashboard.percent+"%";$("avgDifficulty").textContent=(tasks.length? (tasks.reduce((a,t)=>a+Number(t.kesulitan),0)/tasks.length).toFixed(1):"0")+"/5";$("avgDays").textContent=(active.length?Math.round(active.reduce((a,t)=>a+t.sisa_hari,0)/active.length):0)+" hari";makeBars("statusBars",["Selesai","Sedang","Belum"],[dashboard.done,dashboard.in_progress,dashboard.todo]);makeBars("difficultyBars",["Mudah","Sedang","Sulit","Sangat sulit"],[1,2,3,4].map((_,i)=>tasks.filter(t=>Number(t.kesulitan)===i+2).length))}
function makeBars(id,labels,values){let max=Math.max(...values,1);$(id).innerHTML=labels.map((l,i)=>`<div class="bar-item"><b>${values[i]}</b><div class="bar-fill" style="height:${Math.max(4,values[i]/max*125)}px"></div><span>${l}</span></div>`).join("")}
function renderHistory(){let q=($("historySearch")?.value||"").toLowerCase();let done=tasks.filter(t=>+t.status===2&&t.nama.toLowerCase().includes(q));$("historyTable").innerHTML=done.map(t=>`<tr><td>${esc(t.nama)}</td><td>${esc(t.mata_kuliah)}</td><td>${fmt(t.deadline)}</td><td>${t.tanggal_selesai?fmt(t.tanggal_selesai):"—"}</td><td><span class="pill done">Selesai</span></td></tr>`).join("")||'<tr><td colspan="5">Belum ada riwayat tugas.</td></tr>'}
function showPage(name){document.querySelectorAll(".page").forEach(p=>p.classList.add("hidden"));$(name+"Page").classList.remove("hidden");document.querySelectorAll(".nav-link").forEach(a=>a.classList.toggle("active",a.dataset.page===name));const titles={dashboard:"Halo, Mahasiswa! 👋",tasks:"Daftar Tugas",priority:"Prioritas Tugas",stats:"Statistik & Analisis",history:"Riwayat Tugas"};$("greeting").textContent=titles[name];}
function openModal(task=null){$("taskModal").classList.remove("hidden");$("taskForm").reset();$("taskId").value=task?.id||"";$("modalTitle").textContent=task?"Ubah Tugas":"Tambah Tugas Baru";$("givenDate").value=task?.tanggal_pemberian||new Date().toISOString().slice(0,10);$("deadlineDate").value=task?.deadline||"";if(task){$("taskName").value=task.nama;$("taskCourse").value=task.mata_kuliah;$("taskDescription").value=task.deskripsi||"";$("difficulty").value=task.kesulitan;$("taskStatus").value=task.status}}
function closeModal(){$("taskModal").classList.add("hidden")}
async function markDone(id){try{await api(`/api/tasks/${id}/done`,{method:"PATCH"});toast("Tugas ditandai selesai.");await load()}catch(e){toast(e.message)}}
function editTask(id){openModal(tasks.find(t=>t.id===id))}
async function deleteTask(id){if(!confirm("Yakin ingin menghapus tugas ini?"))return;try{await api(`/api/tasks/${id}`,{method:"DELETE"});toast("Tugas dihapus.");await load()}catch(e){toast(e.message)}}
document.addEventListener("click",e=>{let a=e.target.closest("[data-page]");if(a){e.preventDefault();showPage(a.dataset.page)}let add=e.target.closest('[data-action="add"]');if(add)openModal()});
$("taskForm").addEventListener("submit",async e=>{e.preventDefault();let id=$("taskId").value;let data={nama:$("taskName").value.trim(),mata_kuliah:$("taskCourse").value,deskripsi:$("taskDescription").value,tanggal_pemberian:$("givenDate").value,deadline:$("deadlineDate").value,kesulitan:Number($("difficulty").value),status:Number($("taskStatus").value)};if(data.deadline<data.tanggal_pemberian){toast("Deadline tidak boleh sebelum tanggal pemberian.");return}try{await api(id?`/api/tasks/${id}`:"/api/tasks",{method:id?"PUT":"POST",body:JSON.stringify(data)});closeModal();toast("Data tugas berhasil disimpan.");await load();showPage("tasks")}catch(err){toast(err.message)}});
$("closeModal").onclick=$("cancelModal").onclick=closeModal;
$("taskModal").addEventListener("click",e=>{if(e.target===$("taskModal"))closeModal()});
$("searchInput").addEventListener("input",renderTasks);$("statusFilter").addEventListener("change",renderTasks);$("historySearch").addEventListener("input",renderHistory);$("sortPriority").addEventListener("change",renderPriority);
$("notifyBtn").onclick=()=>{let urgent=dashboard.priorities.filter(t=>t.sisa_hari<=3);alert(urgent.length?urgent.map(t=>`${t.nama} — ${t.sisa_hari} hari lagi`).join("\n"):"Tidak ada deadline mendesak.")};
load();
