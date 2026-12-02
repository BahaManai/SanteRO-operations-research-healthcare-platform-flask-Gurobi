(() => {
  const app = document.querySelector('.m6-app');
  if (!app) return;
  const form = document.getElementById('m6-form');
  const panels = [...document.querySelectorAll('.m6-panel')];
  const steps = [...document.querySelectorAll('.m6-step')];
  const selected = document.getElementById('m6-selected');
  const hiddenPrefs = document.getElementById('preferences_json');
  let current = app.dataset.result === 'true' ? 4 : 0;
  let preferences = [];
  try { preferences = JSON.parse(hiddenPrefs.value || '[]'); if (!Array.isArray(preferences)) preferences = []; } catch (_) { preferences = []; }

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const optionFor = id => [...document.querySelectorAll('.m6-person-option')].find(o => o.dataset.id === id);
  const selectedIds = () => [...document.querySelectorAll('.m6-person-check:checked')].map(c => c.value);
  function renderSelected() {
    selected.innerHTML = '';
    const ids = selectedIds();
    document.getElementById('m6-selected-empty').hidden = ids.length > 0;
    document.getElementById('m6-selected-count').textContent = `${ids.length} sélectionné${ids.length > 1 ? 's' : ''}`;
    ids.forEach(id => {
      const o = optionFor(id); if (!o) return;
      const existing = [...document.querySelectorAll('[name="infirmier_id[]"]')].find(x => x.value === id)?.closest('.m6-selected-card');
      const prior = existing?.querySelector('[name="indisponibilites[]"]')?.value;
      const abs = prior ?? o.dataset.selAbsences ?? o.dataset.absences ?? '';
      const unavailable = new Set(abs.split(',').filter(Boolean).map(Number));
      const periodDays = Number(document.getElementById('nb_jours').value);
      const calendar = Array.from({length:Math.ceil(periodDays/7)},(_,week)=>{
        const start=week*7,end=Math.min(start+7,periodDays);
        const weekLabel=periodDays===7?'':`<span class="m6-calendar-week">Semaine ${week+1}</span>`;
        const buttons=Array.from({length:end-start},(_,i)=>{const day=start+i,active=unavailable.has(day);return `<button type="button" data-calendar-day="${day}" class="${active?'unavailable':''}" aria-pressed="${active}" aria-label="${active?'Retirer':'Ajouter'} l’indisponibilité du jour ${day+1}">J${day+1}</button>`}).join('');
        return `<div class="m6-calendar-week-group">${weekLabel}<div class="m6-calendar-days">${buttons}</div></div>`;
      }).join('');
      const card = document.createElement('article'); card.className = 'm6-selected-card';
      card.innerHTML = `<div class="m6-selected-top"><span class="m6-avatar">${esc((o.dataset.first || o.dataset.last || id).slice(0,1).toUpperCase())}</span><span class="m6-person-name"><strong>${esc(`${o.dataset.first || ''} ${o.dataset.last || ''}`.trim() || id)}</strong><small>${esc(id)}</small></span><button type="button" class="m6-remove-person" aria-label="Retirer ${esc(id)}">Retirer</button></div>
        <div class="m6-profile-readonly"><div><span>Contrat</span><strong>${esc(o.dataset.contract)}</strong></div><div><span>Maximum de jours par semaine</span><strong>${esc(o.dataset.daysMax)}</strong></div><div><span>Maximum d’heures par semaine</span><strong>${esc(o.dataset.hoursMax)} h</strong></div></div>
        <div class="m6-calendar"><div class="m6-calendar-title">Indisponibilités pour cette période</div>${calendar}<input type="hidden" name="indisponibilites[]" value="${esc([...unavailable].sort((a,b)=>a-b).join(','))}"></div>
        <input type="hidden" name="infirmier_id[]" value="${esc(id)}">`;
      selected.appendChild(card);
    });
    refreshPreferencePeople();
  }
  document.querySelectorAll('.m6-person-check').forEach(c => c.addEventListener('change', renderSelected));
  selected.addEventListener('click', e => {
    const remove = e.target.closest('.m6-remove-person');
    if (remove) { const id = remove.closest('.m6-selected-card').querySelector('[name="infirmier_id[]"]').value; const cb = document.querySelector(`.m6-person-check[value="${CSS.escape(id)}"]`); if(cb) cb.checked = false; renderSelected(); return; }
    const dayButton = e.target.closest('[data-calendar-day]');
    if(dayButton){ dayButton.classList.toggle('unavailable'); dayButton.setAttribute('aria-pressed',dayButton.classList.contains('unavailable')); const card=dayButton.closest('.m6-selected-card'); const vals=[...card.querySelectorAll('[data-calendar-day].unavailable')].map(b=>b.dataset.calendarDay); card.querySelector('[name="indisponibilites[]"]').value=vals.join(','); }
  });
  document.getElementById('m6-search').addEventListener('input', e => { const q=e.target.value.trim().toLocaleLowerCase(); document.querySelectorAll('.m6-person-option').forEach(o=>o.hidden=!o.dataset.search.includes(q)); });

  function refreshPreferencePeople(){ const select=document.getElementById('pref-person'), old=select.value; select.innerHTML='<option value="">Choisir un infirmier</option>'; selectedIds().forEach(id=>{const o=optionFor(id), option=document.createElement('option'); option.value=id; option.textContent=`${o.dataset.first} ${o.dataset.last}`.trim()||id; select.append(option)}); if(selectedIds().includes(old)) select.value=old; }
  function refreshDays(){ const select=document.getElementById('pref-day'), n=Number(document.getElementById('nb_jours').value), old=Number(select.value||0); select.innerHTML=''; for(let d=0;d<n;d++){const opt=document.createElement('option');opt.value=d;opt.textContent=`Jour ${d+1}`;select.append(opt)} select.value=String(Math.min(old,n-1)); }
  function renderPreferences(){ hiddenPrefs.value=JSON.stringify(preferences); const list=document.getElementById('m6-pref-list'), count=document.getElementById('m6-pref-count'); count.textContent=`${preferences.length} préférence${preferences.length>1?'s':''}`; if(!preferences.length){list.innerHTML='<p class="m6-empty">Aucune préférence ajoutée.</p>';return} list.innerHTML=preferences.map((p,i)=>{const o=optionFor(String(p.infirmier));const name=o?(`${o.dataset.first} ${o.dataset.last}`.trim()||p.infirmier):p.infirmier; return `<div class="m6-pref-row"><strong>${esc(name)}</strong><span>Jour ${Number(p.jour)+1}</span><span>${({matin:'Matin',soir:'Soir',nuit:'Nuit'})[p.service]}</span><span>${p.souhaite?'Souhaite ce poste':'Préfère éviter'}</span><span>Pénalité ${p.penalite??document.getElementById('penalite_preferences').value}</span><button type="button" data-remove-pref="${i}" aria-label="Supprimer la préférence">Supprimer</button></div>`}).join(''); }
  document.getElementById('m6-add-pref').addEventListener('click',()=>{const id=document.getElementById('pref-person').value;if(!id){alert('Choisissez un infirmier pour cette préférence.');return} const penalty=document.getElementById('pref-penalty').value;const p={infirmier:id,jour:Number(document.getElementById('pref-day').value),service:document.getElementById('pref-service').value,souhaite:document.querySelector('[name="pref-type"]:checked').value==='true'};if(penalty!=='')p.penalite=Number(penalty); preferences.push(p);renderPreferences();});
  document.getElementById('m6-pref-list').addEventListener('click',e=>{const b=e.target.closest('[data-remove-pref]');if(b){preferences.splice(Number(b.dataset.removePref),1);renderPreferences()}});
  document.querySelectorAll('[name="period_choice"]').forEach(r=>r.addEventListener('change',()=>{document.getElementById('nb_jours').value=r.value;app.dataset.days=r.value;refreshDays();renderSelected();updatePeriod();updateSummary()}));
  function updatePeriod(){const days=Number(document.getElementById('nb_jours').value);const tabs=document.getElementById('m6-week-tabs');tabs.hidden=days===7;document.querySelectorAll('.m6-day-input').forEach(el=>{const d=Number(el.dataset.day);el.hidden=days===7?d>=7:Math.floor(d/7)!==0});document.querySelectorAll('.m6-calendar-days').forEach(grid=>[...grid.children].forEach((b,i)=>b.hidden=i>=days));}
  document.getElementById('m6-week-tabs').addEventListener('click',e=>{const b=e.target.closest('[data-week]');if(!b)return;document.querySelectorAll('#m6-week-tabs button').forEach(x=>x.classList.toggle('active',x===b));const week=Number(b.dataset.week);document.querySelectorAll('.m6-day-input').forEach(el=>el.hidden=Math.floor(Number(el.dataset.day)/7)!==week);updateSummary()});
  document.getElementById('m6-demand-grid').addEventListener('click',e=>{const b=e.target.closest('[data-delta]');if(!b)return;const input=b.parentElement.querySelector('input');input.value=Math.max(0,Number(input.value||0)+Number(b.dataset.delta));input.dispatchEvent(new Event('input',{bubbles:true}))});
  document.getElementById('m6-demand-grid').addEventListener('input',updateSummary);
  function updateSummary(){const days=Number(document.getElementById('nb_jours').value),week=Number(document.querySelector('#m6-week-tabs button.active')?.dataset.week||0),items=[];for(let d=0;d<days;d++){if(days===28&&Math.floor(d/7)!==week)continue;const total=['matin','soir','nuit'].reduce((a,s)=>a+Number(document.querySelector(`[name="besoin_${s}_${d}"]`).value||0),0);items.push(`J${d+1} : ${total}`)}document.getElementById('m6-day-summary').textContent=`Total d’infirmiers requis par jour · ${items.join('  |  ')}`}
  function showStep(n){current=Math.max(0,Math.min(4,n));panels.forEach((p,i)=>p.hidden=i!==current);steps.forEach((s,i)=>{s.classList.toggle('active',i===current);s.classList.toggle('done',i<current);s.setAttribute('aria-current',i===current?'step':'false')});if(current===3)refreshDays();if(current===4){renderReview();renderPreferences()}window.scrollTo({top:0,behavior:'smooth'})}
  function validateStep(n){if(n===0&&selectedIds().length===0){alert('Sélectionnez au moins un infirmier pour continuer.');return false}return true}
  document.querySelectorAll('[data-next]').forEach(b=>b.addEventListener('click',()=>{if(validateStep(current)){if(current===3)renderPreferences();showStep(current+1)}}));document.querySelectorAll('[data-prev]').forEach(b=>b.addEventListener('click',()=>showStep(current-1)));steps.forEach((s,i)=>s.addEventListener('click',()=>{if(i<=current||validateStep(current))showStep(i)}));
  function renderReview(){document.getElementById('m6-review').innerHTML=`<span>${document.getElementById('nb_jours').value} jours</span><span>${selectedIds().length} infirmier(s)</span><span>${preferences.length} préférence(s)</span><span>Calcul limité à ${esc(document.getElementById('limite_temps').value)} s</span>`}
  form.addEventListener('submit',e=>{if(!validateStep(0)){e.preventDefault();showStep(0);return}hiddenPrefs.value=JSON.stringify(preferences);const submit=document.getElementById('m6-submit');submit.disabled=true;submit.textContent='Calcul du planning…';submit.setAttribute('aria-busy','true')});
  document.getElementById('m6-print')?.addEventListener('click',()=>window.print());document.getElementById('m6-csv')?.addEventListener('click',()=>{const rows=[...document.querySelectorAll('.m6-result-table tr')].map(tr=>[...tr.children].map(td=>'"'+td.innerText.replaceAll('"','""')+'"').join(';')).join('\r\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+rows],{type:'text/csv;charset=utf-8'}));a.download='planning-personnel.csv';a.click();URL.revokeObjectURL(a.href)});
  renderSelected();refreshDays();renderPreferences();updatePeriod();updateSummary();showStep(current);
})();
