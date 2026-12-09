(() => {
  const state = {
    data: null,
    reports: [],
    activeTab: 'visao_geral',
    funcMode: 'funcao', // 'funcao' | 'subfuncao'
    severityFilter: 'todas',
    selectedReportDate: null,
    charts: {},
    lastConsolidatedRows: [],
  };

  const el = (id) => document.getElementById(id);

  const esc = (str) =>
    String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');

  const na = (v) =>
    v !== undefined && v !== null && String(v).trim() !== '' && String(v).trim() !== 'NA'
      ? String(v).trim()
      : 'NA';

  const numOrNull = (v) => {
    if (v === undefined || v === null || v === '' || v === 'NA') return null;
    const n = Number(v);
    return Number.isNaN(n) ? null : n;
  };

  const fmtCompactBRL = (v) => {
    const n = Number(v);
    if (Number.isNaN(n) || n === 0) return 'R$ 0';
    const abs = Math.abs(n);
    if (abs >= 1e12) return `R$ ${(n / 1e12).toFixed(2).replace('.', ',')} tri`;
    if (abs >= 1e9) return `R$ ${(n / 1e9).toFixed(1).replace('.', ',')} bi`;
    if (abs >= 1e6) return `R$ ${(n / 1e6).toFixed(1).replace('.', ',')} mi`;
    return `R$ ${Math.round(n).toLocaleString('pt-BR')}`;
  };

  const chartMoneyScale = {
    ticks: { callback: (val) => fmtCompactBRL(val) },
  };

  const chartTooltipBRL = {
    callbacks: {
      label: (ctx) => {
        const v = ctx.parsed?.y ?? ctx.parsed?.x ?? ctx.parsed;
        return `${ctx.dataset?.label || ctx.label || ''}: ${fmtBRL(v)}`;
      },
    },
  };

  const fmtBRL = (val) =>
    new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 }).format(val || 0);

  const fmtBRLOrNA = (val) => {
    const n = numOrNull(val);
    if (n === null) return 'NA';
    return fmtBRL(n);
  };

  const fmtPct = (num, den) => {
    const n = numOrNull(num);
    const d = numOrNull(den);
    if (n === null || d === null || d <= 0) return '0,0%';
    return `${((n / d) * 100).toFixed(1).replace('.', ',')}%`;
  };

  const isFederal = (item) => !item?.esfera || String(item.esfera).toLowerCase() === 'federal';

  function getOrgaoLabel(item) {
    const cod = na(item.codigo_orgao);
    const desc = na(item.descricao_orgao || item.orgao);
    if (cod !== 'NA' && desc !== 'NA') return `${cod} - ${desc}`;
    return desc !== 'NA' ? desc : cod;
  }

  function getFilters() {
    return {
      ano: el('filterAno').value,
      orgao: el('filterOrgao').value,
      tematica: el('filterTematica').value,
      instrumento: el('filterInstrumento').value,
      semDivida: el('filterSemDivida')?.value === 'sem_gnd6',
      search: el('filterSearch').value.trim().toLowerCase(),
    };
  }

  function matchesFilters(item, f, checkInstrument = false) {
    if (!isFederal(item)) return false;
    if (f.ano !== 'Todos' && item.ano && String(item.ano) !== f.ano) return false;
    if (f.semDivida && String(item.codigo_gnd || '') === '6') return false;
    if (f.orgao !== 'Todos') {
      const itemOrgaoKey = na(item.codigo_orgao) !== 'NA' ? na(item.codigo_orgao) : na(item.descricao_orgao || item.orgao);
      const itemOrgaoDesc = na(item.descricao_orgao || item.orgao);
      const directMatch = itemOrgaoKey === f.orgao || itemOrgaoDesc === f.orgao;
      if (!directMatch) {
        // Para registros PNCP (cujo codigo_orgao é CNPJ de 14 dígitos), cruza pelo nome normalizado do Órgão SIOP
        const selectedDesc = state.orgaoDescByCode?.[f.orgao];
        const norm = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
        if (selectedDesc && /^\d{14}$/.test(itemOrgaoKey)) {
          const core = norm(selectedDesc).replace(/^ministerio d[aeo]s?\s+/, '').trim();
          if (!core || !norm(itemOrgaoDesc).includes(core)) return false;
        } else {
          return false;
        }
      }
    }
    if (f.tematica !== 'Todas' && na(item.tematica) !== f.tematica) return false;
    if (checkInstrument && f.instrumento !== 'Todos' && item.instrumento && item.instrumento !== f.instrumento) return false;
    if (f.search) {
      const hay = JSON.stringify(item).toLowerCase();
      if (!hay.includes(f.search)) return false;
    }
    return true;
  }

  function renderChart(id, config) {
    const canvas = el(id);
    if (!canvas) return;
    if (state.charts[id]) state.charts[id].destroy();
    const ctx = canvas.getContext('2d');
    state.charts[id] = new Chart(ctx, config);
  }

  function populateOrgaoSelectors() {
    const selectedAno = el('filterAno')?.value || 'Todos';
    const baseRows = (state.data?.orcamento || []).filter(
      (r) => isFederal(r) && (selectedAno === 'Todos' || String(r.ano) === selectedAno)
    );

    const orgaoMap = new Map();
    state.orgaoDescByCode = {};
    const addOrgao = (r) => {
      const desc = na(r.descricao_orgao || r.orgao);
      const cod = na(r.codigo_orgao);
      if (desc === 'NA' && cod === 'NA') return;
      if (/^\d{14}$/.test(cod)) return; // Nunca misturar CNPJ de 14 dígitos do PNCP no combo SIOP
      const key = cod !== 'NA' ? cod : desc;
      if (!orgaoMap.has(key)) {
        orgaoMap.set(key, cod !== 'NA' && desc !== 'NA' ? `${cod} — ${desc}` : desc);
        if (desc !== 'NA') state.orgaoDescByCode[key] = desc;
      }
    };

    // Apenas órgãos orçamentários oficiais (SIOP) do recorte de ano ativo
    baseRows.forEach(addOrgao);

    const sorted = [...orgaoMap.entries()].sort((a, b) => a[0].localeCompare(b[0], 'pt-BR', { numeric: true }));
    const targets = [el('filterOrgao'), el('detalhamentoOrgaoFilter')].filter(Boolean);

    targets.forEach((sel) => {
      const prev = sel.value;
      sel.innerHTML = '<option value="Todos">Todos os Órgãos Federais</option>';
      sorted.forEach(([key, label]) => {
        const opt = document.createElement('option');
        opt.value = key;
        opt.textContent = label;
        sel.appendChild(opt);
      });
      sel.value = prev && orgaoMap.has(prev) ? prev : 'Todos';
    });

    // Populate Função, RP, and GND selectors in Tab 2 com base nos registros disponíveis
    const fillDim = (selId, defaultLabel, codeKey, descKey) => {
      const sel = el(selId);
      if (!sel) return;
      const prev = sel.value;
      const map = new Map();
      baseRows.forEach((r) => {
        const c = na(r[codeKey]);
        const d = na(r[descKey]);
        if (c === 'NA' && d === 'NA') return;
        const k = c !== 'NA' ? c : d;
        if (!map.has(k)) map.set(k, c !== 'NA' && d !== 'NA' ? `${c} — ${d}` : (d !== 'NA' ? d : c));
      });
      const items = [...map.entries()].sort((a, b) => a[0].localeCompare(b[0], 'pt-BR', { numeric: true }));
      sel.innerHTML = `<option value="Todas">${defaultLabel}</option>`;
      items.forEach(([k, lbl]) => {
        const opt = document.createElement('option');
        opt.value = k;
        opt.textContent = lbl;
        sel.appendChild(opt);
      });
      sel.value = prev && map.has(prev) ? prev : 'Todas';
    };

    fillDim('detalhamentoFuncaoFilter', 'Todas as Funções', 'codigo_funcao', 'descricao_funcao');
    fillDim('detalhamentoRpFilter', 'Todos os RPs', 'codigo_rp', 'descricao_rp');
    fillDim('detalhamentoGndFilter', 'Todos os GNDs', 'codigo_gnd', 'descricao_gnd');
  }

  function getFederalOrcamentoRows(f) {
    return (state.data?.orcamento || []).filter((r) => matchesFilters(r, f));
  }

  function sumNullable(rows, key) {
    const valid = rows.map((r) => numOrNull(r[key])).filter((v) => v !== null);
    if (!valid.length) return null;
    return valid.reduce((s, v) => s + v, 0);
  }

  function renderVisaoGeral(f) {
    const rows = getFederalOrcamentoRows(f).filter((r) => r.nivel !== 'subfuncao');
    const resumoAnualRaw = Array.isArray(state.data?.resumo_anual) ? state.data.resumo_anual : null;

    let ploa = sumNullable(rows, 'ploa');
    let dotIni = sumNullable(rows, 'dotacao_inicial');
    let dotAtu = sumNullable(rows, 'dotacao_atualizada');
    let emp = sumNullable(rows, 'empenhado');
    let liq = sumNullable(rows, 'liquidado');
    let pag = sumNullable(rows, 'pago');

    // If no organ/tematica/search/semDivida filter is active and resumo_anual is provided, prefer full-universe totals
    const noSubFilter = f.orgao === 'Todos' && f.tematica === 'Todas' && !f.semDivida && !f.search;
    let universoLabel = `${rows.length} registros (detalhamento)`;
    if (resumoAnualRaw && resumoAnualRaw.length && noSubFilter) {
      const filteredResumo = f.ano === 'Todos'
        ? resumoAnualRaw
        : resumoAnualRaw.filter((a) => String(a.ano) === f.ano);
      if (filteredResumo.length) {
        const rPloa = sumNullable(filteredResumo, 'ploa');
        const rDotIni = sumNullable(filteredResumo, 'dotacao_inicial');
        const rDotAtu = sumNullable(filteredResumo, 'dotacao_atualizada');
        const rEmp = sumNullable(filteredResumo, 'empenhado');
        const rLiq = sumNullable(filteredResumo, 'liquidado');
        const rPag = sumNullable(filteredResumo, 'pago');
        if (rPloa !== null) ploa = rPloa;
        if (rDotIni !== null) dotIni = rDotIni;
        if (rDotAtu !== null) dotAtu = rDotAtu;
        if (rEmp !== null) emp = rEmp;
        if (rLiq !== null) liq = rLiq;
        if (rPag !== null) pag = rPag;
        universoLabel = f.ano === 'Todos' ? 'Universo integral da União (2020–2026)' : `Universo integral da União (${f.ano})`;
      }
    }

    el('kpiVisaoGeral').innerHTML = `
      <div class="kpi-card kpi-receita">
        <div class="kpi-label">PLOA</div>
        <div class="kpi-value">${fmtBRLOrNA(ploa)}</div>
        <div class="kpi-sub">Projeto de Lei Orçamentária</div>
      </div>
      <div class="kpi-card kpi-receita">
        <div class="kpi-label">Dotação Inicial</div>
        <div class="kpi-value">${fmtBRLOrNA(dotIni)}</div>
        <div class="kpi-sub">LOA aprovada</div>
      </div>
      <div class="kpi-card kpi-despesa">
        <div class="kpi-label">Dotação Atualizada</div>
        <div class="kpi-value">${fmtBRLOrNA(dotAtu)}</div>
        <div class="kpi-sub">${esc(universoLabel)}</div>
      </div>
      <div class="kpi-card kpi-despesa">
        <div class="kpi-label">Empenhado</div>
        <div class="kpi-value">${fmtBRLOrNA(emp)}</div>
        <div class="kpi-sub">${dotAtu ? fmtPct(emp, dotAtu) + ' da dotação' : 'Execução orçamentária'}</div>
      </div>
      <div class="kpi-card kpi-despesa">
        <div class="kpi-label">Liquidado</div>
        <div class="kpi-value">${fmtBRLOrNA(liq)}</div>
        <div class="kpi-sub">${emp ? fmtPct(liq, emp) + ' do empenhado' : 'Entrega verificada'}</div>
      </div>
      <div class="kpi-card kpi-rp">
        <div class="kpi-label">Pago</div>
        <div class="kpi-value">${fmtBRLOrNA(pag)}</div>
        <div class="kpi-sub">${liq && pag !== null ? fmtPct(pag, liq) + ' do liquidado' : 'Desembolso financeiro'}</div>
      </div>
    `;

    const pipeEl = el('executionPipeline');
    if (pipeEl) {
      const pctEmp = dotAtu > 0 ? Math.min(100, (emp / dotAtu) * 100) : 0;
      const pctLiq = emp > 0 ? Math.min(100, (liq / emp) * 100) : 0;
      const pctPag = liq > 0 && pag !== null ? Math.min(100, (pag / liq) * 100) : 0;
      const saldoLiq = emp !== null && liq !== null ? Math.max(0, emp - liq) : 0;
      pipeEl.innerHTML = `
        <div class="pipe-item">
          <div class="pipe-top"><span>Empenhado / Dotação</span><span>${pctEmp.toFixed(1).replace('.', ',')}%</span></div>
          <div class="pipe-bar"><div class="pipe-fill" style="width:${pctEmp.toFixed(1)}%"></div></div>
        </div>
        <div class="pipe-item">
          <div class="pipe-top"><span>Liquidado / Empenhado</span><span>${pctLiq.toFixed(1).replace('.', ',')}%</span></div>
          <div class="pipe-bar"><div class="pipe-fill green" style="width:${pctLiq.toFixed(1)}%"></div></div>
        </div>
        <div class="pipe-item">
          <div class="pipe-top"><span>Pago / Liquidado</span><span>${pctPag.toFixed(1).replace('.', ',')}%</span></div>
          <div class="pipe-bar"><div class="pipe-fill amber" style="width:${pctPag.toFixed(1)}%"></div></div>
        </div>
        <div class="pipe-item">
          <div class="pipe-top"><span>Saldo a Liquidar (RP potencial)</span><span>${fmtCompactBRL(saldoLiq)}</span></div>
          <div class="pipe-bar"><div class="pipe-fill amber" style="width:${Math.min(100, 100 - pctLiq).toFixed(1)}%"></div></div>
        </div>
      `;
    }

    // Annual Evolution Chart (2020-2026)
    let annualSeries = [];
    if (resumoAnualRaw && resumoAnualRaw.length && noSubFilter) {
      annualSeries = [...resumoAnualRaw].sort((a, b) => Number(a.ano) - Number(b.ano));
    } else {
      const fNoYear = { ...f, ano: 'Todos' };
      const allYearsRows = getFederalOrcamentoRows(fNoYear).filter((r) => r.nivel !== 'subfuncao');
      const years = [...new Set(allYearsRows.map((r) => r.ano).filter(Boolean))].sort((a, b) => Number(a) - Number(b));
      annualSeries = years.map((yr) => {
        const yRows = allYearsRows.filter((r) => r.ano === yr);
        return {
          ano: yr,
          ploa: sumNullable(yRows, 'ploa'),
          dotacao_inicial: sumNullable(yRows, 'dotacao_inicial') || 0,
          dotacao_atualizada: sumNullable(yRows, 'dotacao_atualizada') || 0,
          empenhado: sumNullable(yRows, 'empenhado') || 0,
          liquidado: sumNullable(yRows, 'liquidado') || 0,
          pago: sumNullable(yRows, 'pago') || 0,
        };
      });
    }

    const evolDatasets = [
      { label: 'Dotação Inicial', data: annualSeries.map((a) => a.dotacao_inicial ?? 0), borderColor: '#94a3b8', tension: 0.25 },
      { label: 'Dotação Atualizada', data: annualSeries.map((a) => a.dotacao_atualizada ?? 0), borderColor: '#64748b', tension: 0.25 },
      { label: 'Empenhado', data: annualSeries.map((a) => a.empenhado ?? 0), borderColor: '#0b4f6c', tension: 0.25 },
      { label: 'Liquidado', data: annualSeries.map((a) => a.liquidado ?? 0), borderColor: '#1b8a5a', tension: 0.25 },
      { label: 'Pago', data: annualSeries.map((a) => a.pago ?? 0), borderColor: '#c77d00', tension: 0.25 },
    ];
    if (annualSeries.some((a) => numOrNull(a.ploa) !== null)) {
      evolDatasets.unshift({
        label: 'PLOA',
        data: annualSeries.map((a) => a.ploa ?? null),
        borderColor: '#6366f1',
        borderDash: [5, 4],
        tension: 0.25,
      });
    }

    renderChart('chartEvolucaoAnual', {
      type: 'line',
      data: {
        labels: annualSeries.map((a) => String(a.ano)),
        datasets: evolDatasets,
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: chartMoneyScale },
        plugins: { legend: { position: 'bottom' }, tooltip: chartTooltipBRL },
      },
    });

    // Top Órgãos Federais
    const orgaoTotals = {};
    rows.forEach((r) => {
      const lbl = getOrgaoLabel(r);
      orgaoTotals[lbl] = (orgaoTotals[lbl] || 0) + (Number(r.empenhado) || 0);
    });
    const topOrgaos = Object.entries(orgaoTotals).sort((a, b) => b[1] - a[1]).slice(0, 10);

    renderChart('chartTopOrgaos', {
      type: 'bar',
      data: {
        labels: topOrgaos.map((x) => x[0].slice(0, 36)),
        datasets: [{ label: 'Empenhado (R$)', data: topOrgaos.map((x) => x[1]), backgroundColor: '#0b4f6c' }],
      },
      options: {
        indexAxis: 'y',
        responsive: true,
        maintainAspectRatio: false,
        scales: { x: chartMoneyScale },
        plugins: { legend: { display: false }, tooltip: chartTooltipBRL },
      },
    });
  }

  function getSortedDetalhamentoRows(f) {
    let rows = getFederalOrcamentoRows(f);
    const fnFilter = el('detalhamentoFuncaoFilter')?.value;
    const rpFilter = el('detalhamentoRpFilter')?.value;
    const gndFilter = el('detalhamentoGndFilter')?.value;
    const localSearch = (el('detalhamentoSearch')?.value || '').trim().toLowerCase();

    if (fnFilter && fnFilter !== 'Todas' && fnFilter !== 'Todos') {
      rows = rows.filter((r) => na(r.codigo_funcao) === fnFilter || na(r.descricao_funcao) === fnFilter);
    }
    if (rpFilter && rpFilter !== 'Todas' && rpFilter !== 'Todos') {
      rows = rows.filter((r) => na(r.codigo_rp) === rpFilter || na(r.descricao_rp) === rpFilter);
    }
    if (gndFilter && gndFilter !== 'Todas' && gndFilter !== 'Todos') {
      rows = rows.filter((r) => na(r.codigo_gnd) === gndFilter || na(r.descricao_gnd) === gndFilter);
    }
    if (localSearch) {
      rows = rows.filter((r) => JSON.stringify(r).toLowerCase().includes(localSearch));
    }

    const cmpStr = (a, b) => String(a || 'ZZZ').localeCompare(String(b || 'ZZZ'), 'pt-BR', { numeric: true });
    const sortMode = el('detalhamentoSort')?.value || 'orgao_asc';

    return [...rows].sort((a, b) => {
      if (sortMode === 'dotacao_desc') return (Number(b.dotacao_atualizada) || 0) - (Number(a.dotacao_atualizada) || 0);
      if (sortMode === 'empenhado_desc') return (Number(b.empenhado) || 0) - (Number(a.empenhado) || 0);
      if (sortMode === 'uo_asc') {
        return cmpStr(a.codigo_uo, b.codigo_uo) || cmpStr(a.codigo_orgao, b.codigo_orgao) || cmpStr(a.codigo_acao, b.codigo_acao);
      }
      if (sortMode === 'acao_asc') {
        return cmpStr(a.codigo_acao, b.codigo_acao) || cmpStr(a.codigo_orgao, b.codigo_orgao) || cmpStr(a.codigo_uo, b.codigo_uo);
      }
      if (sortMode === 'funcao_asc') {
        return cmpStr(a.codigo_funcao, b.codigo_funcao) || cmpStr(a.codigo_subfuncao, b.codigo_subfuncao) || cmpStr(a.codigo_orgao, b.codigo_orgao);
      }
      // Padrão: ordem crescente lógica pelo código do órgão -> UO -> Ação -> Função -> Subfunção -> RP -> GND -> Ano
      return (
        cmpStr(a.codigo_orgao, b.codigo_orgao) ||
        cmpStr(a.codigo_uo, b.codigo_uo) ||
        cmpStr(a.codigo_acao, b.codigo_acao) ||
        cmpStr(a.codigo_funcao, b.codigo_funcao) ||
        cmpStr(a.codigo_subfuncao, b.codigo_subfuncao) ||
        cmpStr(a.codigo_rp, b.codigo_rp) ||
        cmpStr(a.codigo_gnd, b.codigo_gnd) ||
        (Number(a.ano) || 0) - (Number(b.ano) || 0)
      );
    });
  }

  function renderDetalhamento(f) {
    const rows = getSortedDetalhamentoRows(f);
    const countEl = el('detalhamentoCount');
    if (countEl) {
      countEl.textContent = `(Exibindo ${Math.min(rows.length, 200)} de ${rows.length} registros)`;
    }
    const tbody = el('tbodyDetalhamento');
    if (!tbody) return;
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="22">Nenhum registro federal encontrado para os filtros selecionados.</td></tr>';
      return;
    }

    tbody.innerHTML = rows
      .slice(0, 200)
      .map((r) => `
        <tr>
          <td><code>${esc(na(r.ano))}</code></td>
          <td><span class="pill">${esc(na(r.tematica))}</span></td>
          <td class="code-col"><code>${esc(na(r.codigo_orgao))}</code></td>
          <td>${esc(na(r.descricao_orgao || r.orgao))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_uo))}</code></td>
          <td>${esc(na(r.descricao_uo || r.unidade_orcamentaria))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_acao))}</code></td>
          <td>${esc(na(r.descricao_acao || r.acao))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_funcao))}</code></td>
          <td>${esc(na(r.descricao_funcao))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_subfuncao))}</code></td>
          <td>${esc(na(r.descricao_subfuncao))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_rp))}</code></td>
          <td>${esc(na(r.descricao_rp))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_gnd))}</code></td>
          <td>${esc(na(r.descricao_gnd))}</td>
          <td class="num">${fmtBRLOrNA(r.ploa)}</td>
          <td class="num">${fmtBRLOrNA(r.dotacao_atualizada)}</td>
          <td class="num">${fmtBRLOrNA(r.empenhado)}</td>
          <td class="num">${fmtBRLOrNA(r.liquidado)}</td>
          <td class="num">${fmtBRLOrNA(r.pago)}</td>
          <td><small class="hint">${esc(na(r.fonte))}</small></td>
        </tr>`)
      .join('');
  }

  function renderFuncoesConsolidado(f) {
    const isSub = state.funcMode === 'subfuncao';
    el('funcoesTableTitle').textContent = isSub
      ? 'Tabela Consolidada — Por Subfunção'
      : 'Tabela Consolidada — Por Função';
    el('funcoesColLabel').textContent = isSub ? 'Subfunção (SIOP)' : 'Função (SIOP)';

    const sourcePool = isSub && Array.isArray(state.data?.subfuncoes)
      ? state.data.subfuncoes
      : (state.data?.orcamento || []).filter((r) => (isSub ? true : r.nivel !== 'subfuncao'));

    const filtered = sourcePool.filter((r) => matchesFilters(r, f));

    const grouped = new Map();
    filtered.forEach((r) => {
      const cod = isSub ? na(r.codigo_subfuncao) : na(r.codigo_funcao);
      const desc = isSub ? na(r.descricao_subfuncao) : na(r.descricao_funcao);
      const key = `${cod}||${desc}`;
      if (!grouped.has(key)) {
        grouped.set(key, {
          codigo: cod,
          descricao: desc,
          registros: 0,
          ploa: 0,
          hasPloa: false,
          dotacao_inicial: 0,
          dotacao_atualizada: 0,
          empenhado: 0,
          liquidado: 0,
          pago: 0,
          hasPago: false,
        });
      }
      const g = grouped.get(key);
      g.registros += 1;
      const vPloa = numOrNull(r.ploa);
      if (vPloa !== null) {
        g.ploa += vPloa;
        g.hasPloa = true;
      }
      g.dotacao_inicial += Number(r.dotacao_inicial) || 0;
      g.dotacao_atualizada += Number(r.dotacao_atualizada) || 0;
      g.empenhado += Number(r.empenhado) || 0;
      g.liquidado += Number(r.liquidado) || 0;
      const vPago = numOrNull(r.pago);
      if (vPago !== null) {
        g.pago += vPago;
        g.hasPago = true;
      }
    });

    const summaryRows = [...grouped.values()].sort((a, b) => b.empenhado - a.empenhado);
    state.lastConsolidatedRows = summaryRows.map((g) => ({
      nivel: isSub ? 'Subfunção (SIOP)' : 'Função (SIOP)',
      codigo: g.codigo,
      descricao: g.descricao,
      registros: g.registros,
      ploa: g.hasPloa ? g.ploa : 'NA',
      dotacao_inicial: g.dotacao_inicial,
      dotacao_atualizada: g.dotacao_atualizada,
      empenhado: g.empenhado,
      liquidado: g.liquidado,
      pago: g.hasPago ? g.pago : 'NA',
    }));

    const anyPloa = summaryRows.some((g) => g.hasPloa);
    const totPloa = anyPloa ? summaryRows.reduce((s, g) => s + (g.hasPloa ? g.ploa : 0), 0) : null;
    const totDotIni = summaryRows.reduce((s, g) => s + g.dotacao_inicial, 0);
    const totDotAtu = summaryRows.reduce((s, g) => s + g.dotacao_atualizada, 0);
    const totEmp = summaryRows.reduce((s, g) => s + g.empenhado, 0);
    const totLiq = summaryRows.reduce((s, g) => s + g.liquidado, 0);
    const anyPago = summaryRows.some((g) => g.hasPago);
    const totPago = anyPago ? summaryRows.reduce((s, g) => s + (g.hasPago ? g.pago : 0), 0) : null;

    el('kpiFuncoes').innerHTML = `
      <div class="kpi-card kpi-receita"><div class="kpi-label">PLOA</div><div class="kpi-value">${fmtBRLOrNA(totPloa)}</div><div class="kpi-sub">${summaryRows.length} ${isSub ? 'subfunções' : 'funções'}</div></div>
      <div class="kpi-card kpi-receita"><div class="kpi-label">Dotação Inicial</div><div class="kpi-value">${fmtBRL(totDotIni)}</div><div class="kpi-sub">LOA aprovada</div></div>
      <div class="kpi-card kpi-despesa"><div class="kpi-label">Dotação Atualizada</div><div class="kpi-value">${fmtBRL(totDotAtu)}</div><div class="kpi-sub">Recorte exclusivo (${isSub ? 'Subfunção' : 'Função'})</div></div>
      <div class="kpi-card kpi-despesa"><div class="kpi-label">Empenhado</div><div class="kpi-value">${fmtBRL(totEmp)}</div><div class="kpi-sub">${fmtPct(totEmp, totDotAtu)} da dotação</div></div>
      <div class="kpi-card kpi-despesa"><div class="kpi-label">Liquidado</div><div class="kpi-value">${fmtBRL(totLiq)}</div><div class="kpi-sub">${fmtPct(totLiq, totEmp)} do empenhado</div></div>
      <div class="kpi-card kpi-rp"><div class="kpi-label">Pago</div><div class="kpi-value">${fmtBRLOrNA(totPago)}</div><div class="kpi-sub">${totPago !== null ? fmtPct(totPago, totLiq) + ' do liquidado' : 'Não informado na origem'}</div></div>
    `;

    const top12 = summaryRows.slice(0, 12);
    renderChart('chartFuncoesConsolidado', {
      type: 'bar',
      data: {
        labels: top12.map((g) => `${g.codigo} - ${g.descricao}`.slice(0, 34)),
        datasets: [
          { label: 'Dotação Atualizada', data: top12.map((g) => g.dotacao_atualizada), backgroundColor: '#94a3b8' },
          { label: 'Empenhado', data: top12.map((g) => g.empenhado), backgroundColor: '#0b4f6c' },
          { label: 'Liquidado', data: top12.map((g) => g.liquidado), backgroundColor: '#1b8a5a' },
        ],
      },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom' } } },
    });

    const tbody = el('tbodyFuncoes');
    if (!summaryRows.length) {
      tbody.innerHTML = '<tr><td colspan="10">Nenhum registro federal encontrado para os filtros selecionados.</td></tr>';
      return;
    }
    tbody.innerHTML = summaryRows
      .map((g) => `
      <tr>
        <td class="code-col"><code>${esc(g.codigo)}</code></td>
        <td><strong>${esc(g.descricao)}</strong></td>
        <td class="num">${g.registros}</td>
        <td class="num">${g.hasPloa ? fmtBRL(g.ploa) : 'NA'}</td>
        <td class="num">${fmtBRL(g.dotacao_inicial)}</td>
        <td class="num">${fmtBRL(g.dotacao_atualizada)}</td>
        <td class="num">${fmtBRL(g.empenhado)}</td>
        <td class="num">${fmtBRL(g.liquidado)}</td>
        <td class="num">${g.hasPago ? fmtBRL(g.pago) : 'NA'}</td>
        <td class="num">${fmtPct(g.liquidado, g.empenhado)}</td>
      </tr>`)
      .join('');
  }

  function renderContratacoes(f) {
    const rows = (state.data?.contratacoes || []).filter((r) => matchesFilters(r, f, true));
    const totVal = rows.reduce((s, r) => s + (Number(r.valor_contratado ?? r.valor) || 0), 0);
    const convVal = rows.filter((r) => r.instrumento === 'Convênios').reduce((s, r) => s + (Number(r.valor_contratado ?? r.valor) || 0), 0);
    const diarVal = rows.filter((r) => r.instrumento === 'Diárias').reduce((s, r) => s + (Number(r.valor_contratado ?? r.valor) || 0), 0);
    const consVal = rows.filter((r) => r.instrumento === 'Consultorias').reduce((s, r) => s + (Number(r.valor_contratado ?? r.valor) || 0), 0);

    el('kpiContratacoes').innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Total Instrumentos Federais</div><div class="kpi-value">${fmtBRL(totVal)}</div><div class="kpi-sub">${rows.length} registros no recorte</div></div>
      <div class="kpi-card"><div class="kpi-label">Convênios &amp; Repasses</div><div class="kpi-value">${fmtBRL(convVal)}</div><div class="kpi-sub">Transferências voluntárias</div></div>
      <div class="kpi-card"><div class="kpi-label">Consultorias Técnicas</div><div class="kpi-value">${fmtBRL(consVal)}</div><div class="kpi-sub">Serviços especializados</div></div>
      <div class="kpi-card"><div class="kpi-label">Diárias &amp; Passagens</div><div class="kpi-value">${fmtBRL(diarVal)}</div><div class="kpi-sub">Gastos com deslocamentos</div></div>
    `;

    const instMap = {};
    rows.forEach((r) => {
      const k = r.instrumento || r.modalidade || 'Outros';
      instMap[k] = (instMap[k] || 0) + (Number(r.valor_contratado ?? r.valor) || 0);
    });
    renderChart('chartModalidades', {
      type: 'doughnut',
      data: {
        labels: Object.keys(instMap),
        datasets: [{ data: Object.values(instMap), backgroundColor: ['#0b4f6c', '#1b8a5a', '#c77d00', '#b42318', '#6366f1'] }],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom' } } },
    });

    const favMap = {};
    rows.forEach((r) => {
      const name = r.favorecido_nome || r.favorecido || 'Não informado';
      favMap[name] = (favMap[name] || 0) + (Number(r.valor_contratado ?? r.valor) || 0);
    });
    const topFav = Object.entries(favMap).sort((a, b) => b[1] - a[1]).slice(0, 7);
    renderChart('chartFavorecidos', {
      type: 'bar',
      data: {
        labels: topFav.map((x) => x[0].slice(0, 26)),
        datasets: [{ label: 'Valor (R$)', data: topFav.map((x) => x[1]), backgroundColor: '#1b8a5a' }],
      },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
    });

    const tbody = el('tbodyContratacoes');
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="7">Nenhuma contratação, convênio, diária ou consultoria federal encontrada para os filtros.</td></tr>';
      return;
    }
    tbody.innerHTML = rows
      .slice(0, 150)
      .map((r) => `
      <tr>
        <td class="code-col"><code>${esc(na(r.codigo_orgao))}</code></td>
        <td>${esc(na(r.descricao_orgao || r.orgao))}</td>
        <td><strong>${esc(na(r.instrumento || 'Contratos & Licitações'))}</strong><br><small class="hint">${esc(na(r.modalidade))}</small></td>
        <td><span class="pill">${esc(na(r.tematica))}</span></td>
        <td><strong>${esc(na(r.favorecido_nome || r.favorecido))}</strong><br><small class="hint">${esc(na(r.favorecido_cnpj))}</small></td>
        <td class="num">${fmtBRLOrNA(r.valor_contratado ?? r.valor)}</td>
        <td>${r.link_oficial ? `<a href="${esc(r.link_oficial)}" target="_blank" rel="noopener noreferrer">${esc(na(r.fonte))} ↗</a>` : esc(na(r.fonte))}</td>
      </tr>`)
      .join('');
  }

  function parseEmendaSiop(r) {
    let codRp = na(r.codigo_rp);
    if (codRp === 'NA') {
      const m = String(r.tipo || r.codigo || '').match(/RP\s*([678]|\d+)/i);
      if (m) codRp = `RP${m[1]}`;
    }
    const descRp = na(r.descricao_rp || r.tipo);

    let codFunc = na(r.codigo_funcao);
    let descFunc = na(r.descricao_funcao);
    if (codFunc === 'NA' && r.funcao && String(r.funcao).includes('-')) {
      const parts = String(r.funcao).split('-');
      codFunc = na(parts[0]);
      if (descFunc === 'NA') descFunc = na(parts.slice(1).join('-'));
    } else if (descFunc === 'NA') {
      descFunc = na(r.funcao);
    }

    return {
      ano: na(r.ano),
      codigo_rp: codRp,
      descricao_rp: descRp,
      codigo_funcao: codFunc,
      descricao_funcao: descFunc,
      uf: na(r.uf_destino || r.uf),
      empenhado: r.empenhado,
      liquidado: r.liquidado,
      pago: r.pago,
    };
  }

  function renderEmendas(f) {
    const rows = (state.data?.emendas || []).filter((r) => matchesFilters(r, f));
    const parsed = rows.map(parseEmendaSiop);
    const emp = rows.reduce((s, r) => s + (Number(r.empenhado) || 0), 0);
    const liq = rows.reduce((s, r) => s + (Number(r.liquidado) || 0), 0);
    const pag = rows.reduce((s, r) => s + (Number(r.pago) || 0), 0);

    el('kpiEmendas').innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Emendas Federais</div><div class="kpi-value">${rows.length}</div><div class="kpi-sub">Série 2020–2026</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Empenhado</div><div class="kpi-value">${fmtBRL(emp)}</div><div class="kpi-sub">Recurso reservado</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Liquidado</div><div class="kpi-value">${fmtBRL(liq)}</div><div class="kpi-sub">${fmtPct(liq, emp)} do empenhado</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Pago</div><div class="kpi-value">${fmtBRL(pag)}</div><div class="kpi-sub">${fmtPct(pag, emp)} efetivado</div></div>
    `;

    const tipoMap = {};
    parsed.forEach((p, i) => {
      const label = p.codigo_rp !== 'NA' ? `${p.codigo_rp} — ${p.descricao_rp}` : p.descricao_rp;
      tipoMap[label] = (tipoMap[label] || 0) + (Number(rows[i].empenhado) || 0);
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
    parsed.forEach((p, i) => {
      if (!ufMap[p.uf]) ufMap[p.uf] = { emp: 0, pag: 0 };
      ufMap[p.uf].emp += Number(rows[i].empenhado) || 0;
      ufMap[p.uf].pag += Number(rows[i].pago) || 0;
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
    if (!parsed.length) {
      tbody.innerHTML = '<tr><td colspan="9">Nenhuma emenda parlamentar federal encontrada para os filtros selecionados.</td></tr>';
      return;
    }
    tbody.innerHTML = parsed
      .map((p) => `
      <tr>
        <td><code>${esc(p.ano)}</code></td>
        <td class="code-col"><code>${esc(p.codigo_rp)}</code></td>
        <td>${esc(p.descricao_rp)}</td>
        <td class="code-col"><code>${esc(p.codigo_funcao)}</code></td>
        <td>${esc(p.descricao_funcao)}</td>
        <td><span class="pill">${esc(p.uf)}</span></td>
        <td class="num">${fmtBRLOrNA(p.empenhado)}</td>
        <td class="num">${fmtBRLOrNA(p.liquidado)}</td>
        <td class="num">${fmtBRLOrNA(p.pago)}</td>
      </tr>`)
      .join('');
  }

  function renderAuditoriaFontes() {
    const audit = state.data?.metadata?.auditoria_fontes;
    const tbody = el('tbodyComparativoSiopSiconfi');
    const siopBadge = el('siopComparisonBadge');
    const comparativoList = Array.isArray(state.data?.comparativo_siop_siconfi)
      ? state.data.comparativo_siop_siconfi
      : [];

    const siopCmp = audit?.comparacao_siop_siconfi;
    const internalSiop = audit?.consistencia_interna_siop || [];
    if (siopBadge) {
      if (siopCmp && siopCmp.status === 'ok') {
        const diffShow = siopCmp.diferenca_conciliada_pct ?? siopCmp.diferenca_empenhado_pct ?? 0;
        siopBadge.innerHTML = `<span class="status-badge status-ok">SIOP ${esc(siopCmp.exercicio_comparado)} × SICONFI (Conciliado): ${diffShow}% de divergência</span>`;
      } else if (comparativoList.length) {
        siopBadge.innerHTML = `<span class="status-badge status-ok">${comparativoList.length} exercícios comparados (SIOP × SICONFI União)</span>`;
      } else {
        siopBadge.innerHTML = `<span class="status-badge status-na">SIOP × SICONFI: ${esc(siopCmp?.status || 'aguardando execução diária')}</span>`;
      }
    }

    const rowsToRender = [];
    if (siopCmp && siopCmp.status === 'ok') {
      if (siopCmp.siop_exceto_intra != null && siopCmp.siconfi_com_refinanciamento != null) {
        rowsToRender.push({
          chave: `${na(siopCmp.exercicio_comparado)} · Conciliação Contábil (Exceto Intra + Refinanciamento)`,
          fonte: 'SIOP SPARQL (MPO) × SICONFI RREO Anexo 01 (STN)',
          siop: siopCmp.siop_exceto_intra,
          siconfi: siopCmp.siconfi_com_refinanciamento,
          diff: siopCmp.diferenca_conciliada_pct,
          status: Math.abs(siopCmp.diferenca_conciliada_pct ?? 99) <= 0.1 ? 'consistente' : 'atencao',
        });
      }
      rowsToRender.push({
        chave: `${na(siopCmp.exercicio_comparado)} · Empenhado Bruto SIOP × Exceto Intra SICONFI`,
        fonte: 'SIOP SPARQL (MPO) × SICONFI RREO Anexo 01 (STN)',
        siop: siopCmp.siop_empenhado,
        siconfi: siopCmp.siconfi_empenhado,
        diff: siopCmp.diferenca_empenhado_pct,
        status: 'ok',
      });
    }

    internalSiop.forEach((c) => {
      rowsToRender.push({
        chave: `${na(c.ano)} · Consistência Interna (Resumo × Funções × Subfunções)`,
        fonte: 'SIOP / MPO (SPARQL Oficial)',
        siop: c.resumo_empenhado,
        siconfi: c.soma_funcoes_empenhado,
        diff: c.divergencia_funcao_pct,
        status: na(c.status),
      });
    });

    if (!rowsToRender.length) {
      tbody.innerHTML = `
        <tr>
          <td colspan="6">
            Nenhum comparativo SIOP × SICONFI União carregado neste snapshot. Os cruzamentos automáticos entre o endpoint SPARQL do SIOP (MPO) e o SICONFI (União) são preenchidos pela rotina diária.
          </td>
        </tr>`;
      return;
    }

    tbody.innerHTML = rowsToRender
      .map((r) => {
        const isOk = ['ok', 'consistente', 'conferido'].includes(String(r.status).toLowerCase());
        return `
        <tr>
          <td><code>${esc(r.chave)}</code></td>
          <td><small class="hint">${esc(r.fonte)}</small></td>
          <td class="num">${fmtBRLOrNA(r.siop)}</td>
          <td class="num">${fmtBRLOrNA(r.siconfi)}</td>
          <td class="num"><code>${r.diff !== undefined && r.diff !== null ? esc(r.diff) + '%' : 'NA'}</code></td>
          <td><span class="status-badge ${isOk ? 'status-ok' : 'status-warn'}">${esc(r.status)}</span></td>
        </tr>`;
      })
      .join('');
  }

  function renderCruzamentos(f) {
    renderAuditoriaFontes();

    const rows = (state.data?.cruzamentos || []).filter((r) => {
      if (!matchesFilters(r, f)) return false;
      if (state.severityFilter !== 'todas' && r.severidade !== state.severityFilter) return false;
      return true;
    });
    const container = el('findingsContainer');
    if (!rows.length) {
      container.innerHTML = '<div class="card">Nenhum achado técnico federal para os filtros selecionados.</div>';
      return;
    }
    container.innerHTML = rows
      .map((a) => `
      <div class="finding-card sev-${esc(a.severidade)}">
        <div class="finding-meta">
          <span>${esc(na(a.categoria))} · União (Federal) · ${esc(na(a.tematica || 'Geral'))}</span>
          <span>${esc(na(a.indicador))}</span>
        </div>
        <h4>${esc(na(a.titulo))}</h4>
        <p>${esc(na(a.resumo_cidadao))}</p>
        <div class="finding-footer">
          <span>Ano: ${esc(na(a.ano))}</span>
          <span>Fontes: ${esc((a.fontes_cruzadas || []).join(' × '))}</span>
        </div>
      </div>`)
      .join('');
  }

  function markdownToHtml(md) {
    return esc(md)
      .replace(/^### (.*)$/gm, '<h3>$1</h3>')
      .replace(/^## (.*)$/gm, '<h2>$1</h2>')
      .replace(/^# (.*)$/gm, '<h1>$1</h1>')
      .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.*?)\*/g, '<em>$1</em>')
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
      .map((r) => `
      <li class="report-item ${r.date === chosen.date ? 'active' : ''}" data-date="${esc(r.date)}" tabindex="0" role="button" aria-pressed="${r.date === chosen.date ? 'true' : 'false'}">
        <div class="report-item-date">${esc(r.date)}</div>
        <div class="report-item-sub">${esc(r.highlights?.achados_total || 0)} achados · ${esc(r.top_finding || '').slice(0, 62)}...</div>
      </li>`)
      .join('');

    listEl.querySelectorAll('.report-item').forEach((li) => {
      const selectReport = () => {
        const d = li.getAttribute('data-date');
        window.location.hash = `relatorio/${d}`;
        renderReports(d);
      };
      li.addEventListener('click', selectReport);
      li.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          selectReport();
        }
      });
    });

    el('reportTitle').textContent = chosen.title;
    el('reportMeta').textContent = `Gerado em ${chosen.generated_at} · Arquivo: ${chosen.file}`;
    el('reportBody').innerHTML = markdownToHtml(chosen.markdown || '');
    el('btnDownloadMd').href = chosen.file;
  }

  function switchTab(tabId) {
    state.activeTab = tabId;
    document.querySelectorAll('.tab-btn').forEach((b) => {
      const isActive = b.dataset.tab === tabId;
      b.classList.toggle('active', isActive);
      b.setAttribute('aria-selected', String(isActive));
    });
    document.querySelectorAll('.tab-panel').forEach((p) => p.classList.toggle('active', p.id === `tab-${tabId}`));
  }

  function renderAll() {
    if (!state.data) return;
    const f = getFilters();
    renderVisaoGeral(f);
    renderDetalhamento(f);
    renderFuncoesConsolidado(f);
    renderContratacoes(f);
    renderEmendas(f);
    renderCruzamentos(f);
  }

  function exportCSV(filename, rows) {
    if (!rows || !rows.length) return;
    const cols = Object.keys(rows[0]);
    const lines = [
      cols.join(';'),
      ...rows.map((r) => cols.map((c) => `"${String(r[c] ?? 'NA').replace(/"/g, '""')}"`).join(';')),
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
        fetch('data/dashboard_data.json', { cache: 'no-store' }),
        fetch('data/reports_index.json', { cache: 'no-store' }),
      ]);
      if (!dashResp.ok || !repResp.ok) {
        throw new Error(`HTTP ${dashResp.status} / ${repResp.status}`);
      }
      state.data = await dashResp.json();
      state.reports = await repResp.json();

      const rawDt = state.data.metadata?.atualizado_em;
      let formattedDt = state.data.metadata?.data_referencia || 'Hoje';
      if (rawDt) {
        const dtObj = new Date(rawDt);
        if (!isNaN(dtObj.getTime())) {
          formattedDt =
            dtObj.toLocaleString('pt-BR', {
              timeZone: 'America/Sao_Paulo',
              day: '2-digit',
              month: '2-digit',
              year: 'numeric',
              hour: '2-digit',
              minute: '2-digit',
              second: '2-digit',
            }) + ' (BRT)';
        }
      }
      el('lastUpdateBadge').textContent = `Atualizado: ${formattedDt}`;
      if (el('syncDateTimeField')) el('syncDateTimeField').textContent = formattedDt;

      const audit = state.data.metadata?.auditoria_fontes;
      if (el('auditSummaryField')) {
        const cmp = audit?.comparacao_siop_siconfi;
        const siopSt = cmp?.status === 'ok'
          ? `SIOP × SICONFI ${cmp.exercicio_comparado} conciliado (${cmp.diferenca_conciliada_pct ?? cmp.diferenca_empenhado_pct ?? 0}% de divergência)`
          : 'SIOP + SICONFI União + PNCP';
        el('auditSummaryField').textContent = siopSt;
      }

      populateOrgaoSelectors();
      renderAll();

      const hash = window.location.hash;
      if (hash.startsWith('#relatorio/')) {
        switchTab('relatorios');
        renderReports(hash.replace('#relatorio/', ''));
      } else if (hash === '#relatorios') {
        switchTab('relatorios');
        renderReports();
      } else {
        renderReports();
      }
    } catch (err) {
      el('lastUpdateBadge').textContent = 'Erro ao carregar dados';
      const mainEl = document.querySelector('main');
      if (mainEl && !document.getElementById('loadErrorBanner')) {
        const banner = document.createElement('div');
        banner.id = 'loadErrorBanner';
        banner.setAttribute('role', 'alert');
        banner.style.cssText = 'background:#fef3f2;border:1px solid #fecdca;color:#b42318;padding:14px 18px;border-radius:10px;margin:16px 0;font-weight:600;';
        banner.textContent = 'Não foi possível carregar os dados do Observatório no momento. Verifique sua conexão e recarregue a página.';
        mainEl.prepend(banner);
      }
      console.error(err);
    }
  }

  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  document.querySelectorAll('.seg-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.seg-btn').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      state.funcMode = btn.dataset.funcMode;
      if (state.data) renderFuncoesConsolidado(getFilters());
    });
  });

  el('btnGoReports').addEventListener('click', (e) => {
    e.preventDefault();
    switchTab('relatorios');
    window.location.hash = 'relatorios';
  });

  ['filterAno', 'filterOrgao', 'filterTematica', 'filterInstrumento', 'filterSemDivida'].forEach((id) => {
    if (!el(id)) return;
    el(id).addEventListener('change', () => {
      if (id === 'filterAno') {
        populateOrgaoSelectors();
      }
      if (id === 'filterOrgao' && el('detalhamentoOrgaoFilter')) {
        el('detalhamentoOrgaoFilter').value = el('filterOrgao').value;
      }
      renderAll();
    });
  });

  if (el('detalhamentoOrgaoFilter')) {
    el('detalhamentoOrgaoFilter').addEventListener('change', () => {
      el('filterOrgao').value = el('detalhamentoOrgaoFilter').value;
      renderAll();
    });
  }

  ['detalhamentoFuncaoFilter', 'detalhamentoRpFilter', 'detalhamentoGndFilter', 'detalhamentoSort'].forEach((id) => {
    if (el(id)) el(id).addEventListener('change', () => renderDetalhamento(getFilters()));
  });
  if (el('detalhamentoSearch')) {
    el('detalhamentoSearch').addEventListener('input', () => renderDetalhamento(getFilters()));
  }

  el('filterSearch').addEventListener('input', renderAll);

  el('btnResetFilters').addEventListener('click', () => {
    el('filterAno').value = '2026';
    populateOrgaoSelectors();
    el('filterOrgao').value = 'Todos';
    if (el('detalhamentoOrgaoFilter')) el('detalhamentoOrgaoFilter').value = 'Todos';
    if (el('detalhamentoFuncaoFilter')) el('detalhamentoFuncaoFilter').value = 'Todas';
    if (el('detalhamentoRpFilter')) el('detalhamentoRpFilter').value = 'Todas';
    if (el('detalhamentoGndFilter')) el('detalhamentoGndFilter').value = 'Todas';
    if (el('detalhamentoSort')) el('detalhamentoSort').value = 'orgao_asc';
    if (el('detalhamentoSearch')) el('detalhamentoSearch').value = '';
    el('filterTematica').value = 'Todas';
    el('filterInstrumento').value = 'Todos';
    if (el('filterSemDivida')) el('filterSemDivida').value = 'todos';
    el('filterSearch').value = '';
    renderAll();
  });

  if (el('btnPrintPdf')) {
    el('btnPrintPdf').addEventListener('click', () => window.print());
  }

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
    try {
      if (!navigator.clipboard) throw new Error('Clipboard API indisponível');
      await navigator.clipboard.writeText(url);
      el('btnCopyReportLink').textContent = 'Link Copiado!';
    } catch {
      el('btnCopyReportLink').textContent = 'Copie pela barra de endereços';
    }
    setTimeout(() => (el('btnCopyReportLink').textContent = 'Copiar Link Permanente'), 2000);
  });

  el('btnGlossary').addEventListener('click', () => el('glossaryModal').showModal());
  el('btnCloseGlossary').addEventListener('click', () => el('glossaryModal').close());

  el('btnExportDetalhamento').addEventListener('click', () =>
    exportCSV('siop_federal_detalhamento_2020_2026.csv', getSortedDetalhamentoRows(getFilters()))
  );
  el('btnExportFuncoes').addEventListener('click', () =>
    exportCSV(`siop_federal_${state.funcMode}_2020_2026.csv`, state.lastConsolidatedRows)
  );
  el('btnExportContratacoes').addEventListener('click', () =>
    exportCSV(
      'federal_contratacoes_2020_2026.csv',
      (state.data?.contratacoes || []).filter((r) => matchesFilters(r, getFilters(), true))
    )
  );
  el('btnExportEmendas').addEventListener('click', () =>
    exportCSV(
      'federal_emendas_2020_2026.csv',
      (state.data?.emendas || []).filter((r) => matchesFilters(r, getFilters())).map(parseEmendaSiop)
    )
  );

  init();
})();
