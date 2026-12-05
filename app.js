(() => {
  const state = {
    data: null,
    reports: [],
    activeTab: 'orcamento',
    severityFilter: 'todas',
    selectedReportDate: null,
    charts: {},
  };

  const fmtBRL = (val) =>
    new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 }).format(val || 0);

  const fmtPct = (num, den) => {
    if (!den || den <= 0) return '0,0%';
    return `${((num / den) * 100).toFixed(1).replace('.', ',')}%`;
  };

  const esc = (str) =>
    String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');

  const el = (id) => document.getElementById(id);

  function getFilters() {
    return {
      esfera: el('filterEsfera').value,
      uf: el('filterUF').value,
      municipio: el('filterMunicipio').value,
      search: el('filterSearch').value.trim().toLowerCase(),
    };
  }

  function matchesFilters(item, f) {
    if (f.esfera !== 'Todas' && item.esfera && item.esfera !== f.esfera) return false;
    if (f.uf !== 'Todas' && item.uf && item.uf !== f.uf) return false;
    if (f.municipio !== 'Todos' && item.municipio && item.municipio !== f.municipio) return false;
    if (f.search) {
      const hay = JSON.stringify(item).toLowerCase();
      if (!hay.includes(f.search)) return false;
    }
    return true;
  }

  function populateGeoFilters() {
    const ufs = new Set();
    const muns = new Set();
    const d = state.data;
    [...(d.orcamento || []), ...(d.contratacoes || []), ...(d.emendas || [])].forEach((r) => {
      if (r.uf) ufs.add(r.uf);
      if (r.municipio) muns.add(r.municipio);
    });

    const ufSelect = el('filterUF');
    ufSelect.innerHTML = '<option value="Todas">Todos os Estados + Nacional</option>';
    [...ufs].sort().forEach((u) => {
      const opt = document.createElement('option');
      opt.value = u;
      opt.textContent = u === 'BR' ? 'BR (Nacional)' : u;
      ufSelect.appendChild(opt);
    });

    updateMunicipioOptions();
  }

  function updateMunicipioOptions() {
    const selectedUF = el('filterUF').value;
    const muns = new Set();
    const d = state.data;
    [...(d.orcamento || []), ...(d.contratacoes || []), ...(d.emendas || [])].forEach((r) => {
      if ((selectedUF === 'Todas' || r.uf === selectedUF) && r.municipio) {
        muns.add(r.municipio);
      }
    });
    const munSelect = el('filterMunicipio');
    const prev = munSelect.value;
    munSelect.innerHTML = '<option value="Todos">Todos</option>';
    [...muns].sort().forEach((m) => {
      const opt = document.createElement('option');
      opt.value = m;
      opt.textContent = m;
      munSelect.appendChild(opt);
    });
    if ([...muns].includes(prev)) munSelect.value = prev;
  }

  function renderChart(id, config) {
    if (state.charts[id]) state.charts[id].destroy();
    const ctx = el(id).getContext('2d');
    state.charts[id] = new Chart(ctx, config);
  }

  function renderOrcamento(f) {
    const rows = (state.data.orcamento || []).filter((r) => matchesFilters(r, f));
    const totDot = rows.reduce((s, r) => s + (r.dotacao_atualizada || 0), 0);
    const totEmp = rows.reduce((s, r) => s + (r.empenhado || 0), 0);
    const totLiq = rows.reduce((s, r) => s + (r.liquidado || 0), 0);
    const totPag = rows.reduce((s, r) => s + (r.pago || 0), 0);

    el('kpiOrcamento').innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Dotação Atualizada</div><div class="kpi-value">${fmtBRL(totDot)}</div><div class="kpi-sub">${rows.length} ações/funções filtradas</div></div>
      <div class="kpi-card"><div class="kpi-label">Despesas Empenhadas</div><div class="kpi-value">${fmtBRL(totEmp)}</div><div class="kpi-sub">${fmtPct(totEmp, totDot)} da dotação</div></div>
      <div class="kpi-card"><div class="kpi-label">Despesas Liquidadas</div><div class="kpi-value">${fmtBRL(totLiq)}</div><div class="kpi-sub">${fmtPct(totLiq, totEmp)} do empenhado</div></div>
      <div class="kpi-card"><div class="kpi-label">Despesas Pagas (Est./Real)</div><div class="kpi-value">${fmtBRL(totPag)}</div><div class="kpi-sub">${fmtPct(totPag, totLiq)} do liquidado</div></div>
    `;

    // Chart por Esfera
    const esferas = ['Federal', 'Estadual', 'Municipal'];
    const sumBy = (esf, key) => rows.filter((r) => r.esfera === esf).reduce((s, r) => s + (r[key] || 0), 0);
    renderChart('chartEsfera', {
      type: 'bar',
      data: {
        labels: esferas,
        datasets: [
          { label: 'Dotação Atualizada', data: esferas.map((e) => sumBy(e, 'dotacao_atualizada')), backgroundColor: '#94a3b8' },
          { label: 'Empenhado', data: esferas.map((e) => sumBy(e, 'empenhado')), backgroundColor: '#0b4f6c' },
          { label: 'Liquidado', data: esferas.map((e) => sumBy(e, 'liquidado')), backgroundColor: '#1b8a5a' },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom' } } },
    });

    // Top 8 Ações
    const acaoMap = {};
    rows.forEach((r) => {
      acaoMap[r.acao] = (acaoMap[r.acao] || 0) + (r.empenhado || 0);
    });
    const topAcoes = Object.entries(acaoMap).sort((a, b) => b[1] - a[1]).slice(0, 8);
    renderChart('chartAcoes', {
      type: 'bar',
      data: {
        labels: topAcoes.map((x) => x[0].slice(0, 28)),
        datasets: [{ label: 'Empenhado (R$)', data: topAcoes.map((x) => x[1]), backgroundColor: '#0b4f6c' }],
      },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
    });

    const tbody = el('tbodyOrcamento');
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="9">Nenhum registro orçamentário encontrado para os filtros selecionados.</td></tr>';
      return;
    }
    tbody.innerHTML = rows
      .slice(0, 120)
      .map(
        (r) => `
      <tr>
        <td><span class="pill">${esc(r.esfera)}</span></td>
        <td>${esc(r.uf)} / ${esc(r.municipio)}</td>
        <td>${esc(r.orgao)}</td>
        <td>${esc(r.unidade_orcamentaria)}</td>
        <td>${esc(r.acao)}</td>
        <td class="num">${fmtBRL(r.dotacao_atualizada)}</td>
        <td class="num">${fmtBRL(r.empenhado)}</td>
        <td class="num">${fmtBRL(r.liquidado)}</td>
        <td class="num">${fmtPct(r.liquidado, r.empenhado)}</td>
      </tr>`
      )
      .join('');
  }

  function renderContratacoes(f) {
    const rows = (state.data.contratacoes || []).filter((r) => matchesFilters(r, f));
    const totVal = rows.reduce((s, r) => s + (r.valor_contratado || 0), 0);
    const dispRows = rows.filter((r) => /dispensa|inexigibilidade/i.test(r.modalidade || ''));
    const dispVal = dispRows.reduce((s, r) => s + (r.valor_contratado || 0), 0);
    const favCount = new Set(rows.map((r) => r.favorecido_cnpj)).size;

    el('kpiContratacoes').innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Volume Contratado (PNCP)</div><div class="kpi-value">${fmtBRL(totVal)}</div><div class="kpi-sub">${rows.length} processos na amostra</div></div>
      <div class="kpi-card"><div class="kpi-label">Contratações Diretas</div><div class="kpi-value">${fmtBRL(dispVal)}</div><div class="kpi-sub">${fmtPct(dispVal, totVal)} do volume (${dispRows.length} atos)</div></div>
      <div class="kpi-card"><div class="kpi-label">Favorecidos Distintos</div><div class="kpi-value">${favCount}</div><div class="kpi-sub">Fornecedores identificados</div></div>
      <div class="kpi-card"><div class="kpi-label">Ticket Médio</div><div class="kpi-value">${fmtBRL(rows.length ? totVal / rows.length : 0)}</div><div class="kpi-sub">Valor médio por contratação</div></div>
    `;

    const modMap = {};
    rows.forEach((r) => {
      modMap[r.modalidade] = (modMap[r.modalidade] || 0) + (r.valor_contratado || 0);
    });
    renderChart('chartModalidades', {
      type: 'doughnut',
      data: {
        labels: Object.keys(modMap),
        datasets: [{ data: Object.values(modMap), backgroundColor: ['#0b4f6c', '#c77d00', '#b42318', '#1b8a5a', '#64748b'] }],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom' } } },
    });

    const favMap = {};
    rows.forEach((r) => {
      const name = r.favorecido_nome || 'Não informado';
      favMap[name] = (favMap[name] || 0) + (r.valor_contratado || 0);
    });
    const topFav = Object.entries(favMap).sort((a, b) => b[1] - a[1]).slice(0, 7);
    renderChart('chartFavorecidos', {
      type: 'bar',
      data: {
        labels: topFav.map((x) => x[0].slice(0, 26)),
        datasets: [{ label: 'Valor Contratado (R$)', data: topFav.map((x) => x[1]), backgroundColor: '#1b8a5a' }],
      },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
    });

    const tbody = el('tbodyContratacoes');
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="8">Nenhuma contratação encontrada para os filtros selecionados.</td></tr>';
      return;
    }
    tbody.innerHTML = rows
      .slice(0, 120)
      .map(
        (r) => `
      <tr>
        <td>${esc(r.data_publicacao)}</td>
        <td><span class="pill">${esc(r.esfera)}</span> ${esc(r.uf)}</td>
        <td>${esc(r.orgao)}<br><small class="hint">${esc(r.municipio)}</small></td>
        <td>${esc(r.modalidade)}</td>
        <td><strong>${esc(r.favorecido_nome)}</strong><br><small class="hint">${esc(r.favorecido_cnpj)}</small></td>
        <td>${esc(r.objeto)}</td>
        <td class="num">${fmtBRL(r.valor_contratado)}</td>
        <td><a href="${esc(r.link_oficial)}" target="_blank" rel="noopener">PNCP ↗</a></td>
      </tr>`
      )
      .join('');
  }

  function renderEmendas(f) {
    const rows = (state.data.emendas || []).filter((r) => {
      if (f.uf !== 'Todas' && r.uf !== f.uf) return false;
      if (f.municipio !== 'Todos' && r.municipio !== f.municipio) return false;
      if (f.search && !JSON.stringify(r).toLowerCase().includes(f.search)) return false;
      return true;
    });
    const emp = rows.reduce((s, r) => s + (r.empenhado || 0), 0);
    const liq = rows.reduce((s, r) => s + (r.liquidado || 0), 0);
    const pag = rows.reduce((s, r) => s + (r.pago || 0), 0);

    el('kpiEmendas').innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Emendas Monitoradas</div><div class="kpi-value">${rows.length}</div><div class="kpi-sub">Registros no recorte</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Empenhado</div><div class="kpi-value">${fmtBRL(emp)}</div><div class="kpi-sub">Recurso reservado</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Liquidado</div><div class="kpi-value">${fmtBRL(liq)}</div><div class="kpi-sub">${fmtPct(liq, emp)} do empenhado</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Pago</div><div class="kpi-value">${fmtBRL(pag)}</div><div class="kpi-sub">${fmtPct(pag, emp)} efetivado</div></div>
    `;

    const tipoMap = {};
    rows.forEach((r) => {
      tipoMap[r.tipo] = (tipoMap[r.tipo] || 0) + (r.empenhado || 0);
    });
    renderChart('chartEmendasTipo', {
      type: 'pie',
      data: {
        labels: Object.keys(tipoMap),
        datasets: [{ data: Object.values(tipoMap), backgroundColor: ['#0b4f6c', '#1b8a5a', '#c77d00', '#6366f1'] }],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom' } } },
    });

    const ufMap = {};
    rows.forEach((r) => {
      if (!ufMap[r.uf]) ufMap[r.uf] = { emp: 0, pag: 0 };
      ufMap[r.uf].emp += r.empenhado || 0;
      ufMap[r.uf].pag += r.pago || 0;
    });
    const topUFs = Object.entries(ufMap).sort((a, b) => b[1].emp - a[1].emp).slice(0, 10);
    renderChart('chartEmendasUF', {
      type: 'bar',
      data: {
        labels: topUFs.map((x) => x[0]),
        datasets: [
          { label: 'Empenhado', data: topUFs.map((x) => x[1].emp), backgroundColor: '#0b4f6c' },
          { label: 'Pago', data: topUFs.map((x) => x[1].pag), backgroundColor: '#1b8a5a' },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom' } } },
    });

    const tbody = el('tbodyEmendas');
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="8">Nenhuma emenda encontrada para os filtros selecionados.</td></tr>';
      return;
    }
    tbody.innerHTML = rows
      .map(
        (r) => `
      <tr>
        <td><code>${esc(r.codigo)}</code></td>
        <td>${esc(r.tipo)}</td>
        <td>${esc(r.uf)} — ${esc(r.municipio)}</td>
        <td>${esc(r.funcao)}<br><small class="hint">${esc(r.subfuncao)}</small></td>
        <td class="num">${fmtBRL(r.empenhado)}</td>
        <td class="num">${fmtBRL(r.liquidado)}</td>
        <td class="num">${fmtBRL(r.pago)}</td>
        <td class="num">${fmtPct(r.pago, r.empenhado)}</td>
      </tr>`
      )
      .join('');
  }

  function renderCruzamentos(f) {
    const rows = (state.data.cruzamentos || []).filter((r) => {
      if (!matchesFilters(r, f)) return false;
      if (state.severityFilter !== 'todas' && r.severidade !== state.severityFilter) return false;
      return true;
    });
    const container = el('findingsContainer');
    if (!rows.length) {
      container.innerHTML = '<div class="card">Nenhum achado técnico para os filtros selecionados.</div>';
      return;
    }
    container.innerHTML = rows
      .map(
        (a) => `
      <div class="finding-card sev-${esc(a.severidade)}">
        <div class="finding-meta">
          <span>${esc(a.categoria)} · ${esc(a.esfera)} (${esc(a.uf)})</span>
          <span>${esc(a.indicador)}</span>
        </div>
        <h4>${esc(a.titulo)}</h4>
        <p>${esc(a.resumo_cidadao)}</p>
        <div class="finding-footer">
          <span>Local: ${esc(a.municipio)}</span>
          <span>Fontes: ${esc((a.fontes_cruzadas || []).join(' × '))}</span>
        </div>
      </div>`
      )
      .join('');
  }

  function markdownToHtml(md) {
    return esc(md)
      .replace(/^### (.*)$/gm, '<h3>$1</h3>')
      .replace(/^## (.*)$/gm, '<h2>$1</h2>')
      .replace(/^# (.*)$/gm, '<h1>$1</h1>')
      .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
      .replace(/`(.*?)`/g, '<code>$1</code>')
      .replace(/^- (.*)$/gm, '<li>$1</li>')
      .replace(/\n\n/g, '<br><br>');
  }

  function renderReports(targetDate = null) {
    const list = state.reports || [];
    const listEl = el('reportsList');
    if (!list.length) {
      listEl.innerHTML = '<li>Nenhum relatório gerado ainda.</li>';
      return;
    }

    const chosen = list.find((r) => r.date === targetDate) || list[0];
    state.selectedReportDate = chosen.date;

    listEl.innerHTML = list
      .map(
        (r) => `
      <li class="report-item ${r.date === chosen.date ? 'active' : ''}" data-date="${esc(r.date)}">
        <div class="report-item-date">${esc(r.date)}</div>
        <div class="report-item-sub">${esc(r.highlights?.achados_total || 0)} achados · ${esc(r.top_finding || '').slice(0, 62)}...</div>
      </li>`
      )
      .join('');

    listEl.querySelectorAll('.report-item').forEach((li) => {
      li.addEventListener('click', () => {
        const d = li.getAttribute('data-date');
        window.location.hash = `relatorio/${d}`;
        renderReports(d);
      });
    });

    el('reportTitle').textContent = chosen.title;
    el('reportMeta').textContent = `Gerado em ${chosen.generated_at} · Arquivo: ${chosen.file}`;
    el('reportBody').innerHTML = markdownToHtml(chosen.markdown || '');
    el('btnDownloadMd').href = chosen.file;
  }

  function switchTab(tabId) {
    state.activeTab = tabId;
    document.querySelectorAll('.tab-btn').forEach((b) => b.classList.toggle('active', b.dataset.tab === tabId));
    document.querySelectorAll('.tab-panel').forEach((p) => p.classList.toggle('active', p.id === `tab-${tabId}`));
  }

  function renderAll() {
    if (!state.data) return;
    const f = getFilters();
    renderOrcamento(f);
    renderContratacoes(f);
    renderEmendas(f);
    renderCruzamentos(f);
  }

  function exportCSV(filename, rows) {
    if (!rows || !rows.length) return;
    const cols = Object.keys(rows[0]);
    const lines = [
      cols.join(';'),
      ...rows.map((r) => cols.map((c) => `"${String(r[c] ?? '').replace(/"/g, '""')}"`).join(';')),
    ];
    const blob = new Blob(['\uFEFF' + lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    a.click();
  }

  async function init() {
    try {
      const [dashResp, repResp] = await Promise.all([
        fetch('data/dashboard_data.json'),
        fetch('data/reports_index.json'),
      ]);
      state.data = await dashResp.json();
      state.reports = await repResp.json();

      el('lastUpdateBadge').textContent = `Atualizado: ${state.data.metadata?.data_referencia || 'Hoje'}`;
      populateGeoFilters();
      renderAll();

      // Deep-link para relatórios (#relatorio/YYYY-MM-DD ou #relatorios)
      const hash = window.location.hash;
      if (hash.startsWith('#relatorio/')) {
        const dt = hash.replace('#relatorio/', '');
        switchTab('relatorios');
        renderReports(dt);
      } else if (hash === '#relatorios') {
        switchTab('relatorios');
        renderReports();
      } else {
        renderReports();
      }
    } catch (err) {
      el('lastUpdateBadge').textContent = 'Erro ao carregar dados';
      console.error(err);
    }
  }

  // Event Listeners
  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  el('btnGoReports').addEventListener('click', (e) => {
    e.preventDefault();
    switchTab('relatorios');
    window.location.hash = 'relatorios';
  });

  ['filterEsfera', 'filterMunicipio'].forEach((id) => el(id).addEventListener('change', renderAll));
  el('filterUF').addEventListener('change', () => {
    updateMunicipioOptions();
    renderAll();
  });
  el('filterSearch').addEventListener('input', renderAll);

  el('btnResetFilters').addEventListener('click', () => {
    el('filterEsfera').value = 'Todas';
    el('filterUF').value = 'Todas';
    updateMunicipioOptions();
    el('filterMunicipio').value = 'Todos';
    el('filterSearch').value = '';
    renderAll();
  });

  document.querySelectorAll('.severity-filters .chip').forEach((chip) => {
    chip.addEventListener('click', () => {
      document.querySelectorAll('.severity-filters .chip').forEach((c) => c.classList.remove('active'));
      chip.classList.add('active');
      state.severityFilter = chip.dataset.sev;
      renderCruzamentos(getFilters());
    });
  });

  el('btnCopyReportLink').addEventListener('click', async () => {
    const url = `${window.location.origin}${window.location.pathname}#relatorio/${state.selectedReportDate}`;
    await navigator.clipboard.writeText(url);
    el('btnCopyReportLink').textContent = 'Link Copiado!';
    setTimeout(() => (el('btnCopyReportLink').textContent = 'Copiar Link Permanente'), 2000);
  });

  el('btnGlossary').addEventListener('click', () => el('glossaryModal').showModal());
  el('btnCloseGlossary').addEventListener('click', () => el('glossaryModal').close());

  el('btnExportOrcamento').addEventListener('click', () => exportCSV('orcamento_siconfi.csv', state.data.orcamento));
  el('btnExportContratacoes').addEventListener('click', () => exportCSV('contratacoes_pncp.csv', state.data.contratacoes));
  el('btnExportEmendas').addEventListener('click', () => exportCSV('emendas_parlamentares.csv', state.data.emendas));

  init();
})();
