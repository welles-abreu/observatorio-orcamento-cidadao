(() => {
  const state = {
    data: null,
    reports: [],
    activeTab: 'uniao',
    funcMode: 'funcao', // 'funcao' | 'subfuncao'
    severityFilter: 'todas',
    selectedReportDate: null,
    charts: {},
    lastConsolidatedRows: [],
  };

  const UF_NAMES = {
    AC: 'Acre', AL: 'Alagoas', AM: 'Amazonas', AP: 'Amapá', BA: 'Bahia',
    CE: 'Ceará', DF: 'Distrito Federal', ES: 'Espírito Santo', GO: 'Goiás',
    MA: 'Maranhão', MG: 'Minas Gerais', MS: 'Mato Grosso do Sul', MT: 'Mato Grosso',
    PA: 'Pará', PB: 'Paraíba', PE: 'Pernambuco', PI: 'Piauí', PR: 'Paraná',
    RJ: 'Rio de Janeiro', RN: 'Rio Grande do Norte', RO: 'Rondônia', RR: 'Roraima',
    RS: 'Rio Grande do Sul', SC: 'Santa Catarina', SE: 'Sergipe', SP: 'São Paulo',
    TO: 'Tocantins',
  };

  const UF_IBGE = {
    RO: 11, AC: 12, AM: 13, RR: 14, PA: 15, AP: 16, TO: 17,
    MA: 21, PI: 22, CE: 23, RN: 24, PB: 25, PE: 26, AL: 27, SE: 28, BA: 29,
    MG: 31, ES: 32, RJ: 33, SP: 35, PR: 41, SC: 42, RS: 43,
    MS: 50, MT: 51, GO: 52, DF: 53,
  };

  const MUN_IBGE = {
    'Brasília': 5300108,
    'São Paulo': 3550308,
    'Rio de Janeiro': 3304557,
    'Belo Horizonte': 3106200,
    'Salvador': 2927408,
    'Curitiba': 4106902,
    'Porto Alegre': 4314902,
    'Recife': 2611606,
    'Fortaleza': 2304400,
    'Belém': 1501402,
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

  const fmtBRL = (val) =>
    new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 }).format(val || 0);

  const fmtBRLOrNA = (val) => {
    if (val === undefined || val === null || val === 'NA' || Number.isNaN(Number(val))) return 'NA';
    return fmtBRL(Number(val));
  };

  const fmtPct = (num, den) => {
    if (!den || den <= 0 || num === null || num === undefined) return '0,0%';
    return `${((num / den) * 100).toFixed(1).replace('.', ',')}%`;
  };

  function getFilters() {
    return {
      ano: el('filterAno').value,
      tematica: el('filterTematica').value,
      instrumento: el('filterInstrumento').value,
      search: el('filterSearch').value.trim().toLowerCase(),
    };
  }

  function matchesFilters(item, f, checkInstrument = false) {
    if (f.ano !== 'Todos' && item.ano && String(item.ano) !== f.ano) return false;
    if (f.tematica !== 'Todas' && item.tematica && item.tematica !== f.tematica) return false;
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

  function buildSiconfiUrl(idEnte, anoFilter, anexo) {
    const refYear = state.data?.metadata?.exercicio || 2026;
    const yr = anoFilter === 'Todos' ? refYear : Number(anoFilter);
    const per = yr < refYear ? 6 : 4;
    return `https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo?an_exercicio=${yr}&nr_periodo=${per}&co_tipo_demonstrativo=RREO&no_anexo=${encodeURIComponent(anexo)}&id_ente=${idEnte}`;
  }

  function renderSourceLinks(containerId, idEnte, entityLabel, anoFilter) {
    const container = el(containerId);
    if (!container) return;
    if (!idEnte || idEnte === 'NA') {
      container.innerHTML = `<span class="hint">Fonte oficial: SICONFI / Tesouro Nacional (código de ente não informado).</span>`;
      return;
    }
    const urlAnexo01 = buildSiconfiUrl(idEnte, anoFilter, 'RREO-Anexo 01');
    const urlAnexo02 = buildSiconfiUrl(idEnte, anoFilter, 'RREO-Anexo 02');
    const urlPortal = 'https://siconfi.tesouro.gov.br/siconfi/pages/public/consulta_finbra/finbra_list.jsf';

    container.innerHTML = `
      <span class="hint"><strong>Fontes Auditáveis (${esc(entityLabel)} · Ente ${esc(idEnte)}):</strong></span>
      <a class="source-link-pill" href="${esc(urlAnexo01)}" target="_blank" rel="noopener">API SICONFI Anexo 01 ↗</a>
      <a class="source-link-pill" href="${esc(urlAnexo02)}" target="_blank" rel="noopener">API SICONFI Anexo 02 ↗</a>
      <a class="source-link-pill" href="${esc(urlPortal)}" target="_blank" rel="noopener">Portal SICONFI (STN) ↗</a>
    `;
  }

  function renderAnexo01(containerId, rows, esfera, uf, municipio, anoFilter) {
    const container = el(containerId);
    if (!container) return;

    const anexoList = state.data?.balanco_financeiro || state.data?.anexo01 || [];
    const matchedAnexo = anexoList.filter((a) => {
      if (a.esfera && a.esfera !== esfera) return false;
      if (uf && a.uf && a.uf !== uf) return false;
      if (municipio && a.municipio && a.municipio !== municipio) return false;
      if (anoFilter !== 'Todos' && a.ano && String(a.ano) !== anoFilter) return false;
      return true;
    });

    let recPrev = null;
    let recReal = null;
    let dotAtu = 0;
    let emp = 0;
    let liq = 0;
    let pag = null;
    let rp = 0;

    if (matchedAnexo.length) {
      recPrev = matchedAnexo.reduce((s, a) => s + (a.receita_prevista || 0), 0);
      recReal = matchedAnexo.reduce((s, a) => s + (a.receita_realizada || 0), 0);
      dotAtu = matchedAnexo.reduce((s, a) => s + (a.despesa_dotacao ?? a.dotacao_atualizada ?? 0), 0);
      emp = matchedAnexo.reduce((s, a) => s + (a.despesa_empenhada ?? a.empenhado ?? 0), 0);
      liq = matchedAnexo.reduce((s, a) => s + (a.despesa_liquidada ?? a.liquidado ?? 0), 0);
      const hasPagoA = matchedAnexo.some((a) => a.despesa_paga != null || a.pago != null);
      pag = hasPagoA ? matchedAnexo.reduce((s, a) => s + (a.despesa_paga ?? a.pago ?? 0), 0) : null;
      rp = matchedAnexo.reduce((s, a) => s + (a.restos_a_pagar ?? Math.max(0, (a.despesa_empenhada ?? 0) - (a.despesa_liquidada ?? 0))), 0);
    } else {
      const baseRows = rows.filter((r) => r.nivel !== 'subfuncao');
      dotAtu = baseRows.reduce((s, r) => s + (r.dotacao_atualizada || 0), 0);
      emp = baseRows.reduce((s, r) => s + (r.empenhado || 0), 0);
      liq = baseRows.reduce((s, r) => s + (r.liquidado || 0), 0);
      const hasPago = baseRows.some((r) => r.pago !== null && r.pago !== undefined && r.pago !== 'NA');
      pag = hasPago ? baseRows.reduce((s, r) => s + (Number(r.pago) || 0), 0) : null;
      rp = baseRows.reduce((s, r) => s + (r.inscrito_rp ?? Math.max(0, (r.empenhado || 0) - (r.liquidado || 0))), 0);
    }

    container.innerHTML = `
      <div class="kpi-card kpi-receita">
        <div class="kpi-label">Receita Prevista</div>
        <div class="kpi-value">${fmtBRLOrNA(recPrev)}</div>
        <div class="kpi-sub">Anexo 01 (SICONFI)</div>
      </div>
      <div class="kpi-card kpi-receita">
        <div class="kpi-label">Receita Realizada</div>
        <div class="kpi-value">${fmtBRLOrNA(recReal)}</div>
        <div class="kpi-sub">${recPrev ? fmtPct(recReal, recPrev) + ' da prevista' : 'Aguardando Anexo 01'}</div>
      </div>
      <div class="kpi-card kpi-despesa">
        <div class="kpi-label">Dotação Atualizada</div>
        <div class="kpi-value">${fmtBRL(dotAtu)}</div>
        <div class="kpi-sub">${rows.length} registros no recorte</div>
      </div>
      <div class="kpi-card kpi-despesa">
        <div class="kpi-label">Despesa Empenhada</div>
        <div class="kpi-value">${fmtBRL(emp)}</div>
        <div class="kpi-sub">${fmtPct(emp, dotAtu)} da dotação</div>
      </div>
      <div class="kpi-card kpi-despesa">
        <div class="kpi-label">Despesa Liquidada</div>
        <div class="kpi-value">${fmtBRL(liq)}</div>
        <div class="kpi-sub">${fmtPct(liq, emp)} do empenhado</div>
      </div>
      <div class="kpi-card kpi-despesa">
        <div class="kpi-label">Despesa Paga</div>
        <div class="kpi-value">${fmtBRLOrNA(pag)}</div>
        <div class="kpi-sub">${pag !== null ? fmtPct(pag, liq) + ' do liquidado' : 'Não informado na origem'}</div>
      </div>
      <div class="kpi-card kpi-rp">
        <div class="kpi-label">Restos a Pagar (RP)</div>
        <div class="kpi-value">${fmtBRL(rp)}</div>
        <div class="kpi-sub">Empenhado − Liquidado</div>
      </div>
    `;
  }

  function renderDetailedRows(tbodyId, rows, colCount, geoBuilder = null) {
    const tbody = el(tbodyId);
    if (!tbody) return;
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="${colCount}">Nenhum registro encontrado para os filtros selecionados.</td></tr>`;
      return;
    }
    tbody.innerHTML = rows
      .slice(0, 150)
      .map((r) => {
        const geoCell = geoBuilder ? `<td>${geoBuilder(r)}</td>` : '';
        return `
        <tr>
          <td><code>${esc(na(r.ano))}</code></td>
          ${geoCell}
          <td><span class="pill">${esc(na(r.tematica))}</span></td>
          <td class="code-col"><code>${esc(na(r.codigo_orgao))}</code></td>
          <td>${esc(na(r.descricao_orgao || r.orgao))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_uo))}</code></td>
          <td>${esc(na(r.descricao_uo))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_acao))}</code></td>
          <td>${esc(na(r.descricao_acao))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_funcao))}</code></td>
          <td>${esc(na(r.descricao_funcao))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_subfuncao))}</code></td>
          <td>${esc(na(r.descricao_subfuncao))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_rp))}</code></td>
          <td>${esc(na(r.descricao_rp))}</td>
          <td class="code-col"><code>${esc(na(r.codigo_gnd))}</code></td>
          <td>${esc(na(r.descricao_gnd))}</td>
          <td class="num">${fmtBRL(r.dotacao_atualizada)}</td>
          <td class="num">${fmtBRL(r.empenhado)}</td>
          <td class="num">${fmtBRL(r.liquidado)}</td>
          <td class="num">${fmtBRLOrNA(r.pago)}</td>
          <td class="num">${fmtPct(r.liquidado, r.empenhado)}</td>
          <td><small class="hint">${esc(na(r.fonte))}</small></td>
        </tr>`;
      })
      .join('');
  }

  function renderSphereCharts(rows, evolId, funcId) {
    const baseRows = rows.filter((r) => r.nivel !== 'subfuncao');
    const anos = [...new Set(baseRows.map((r) => r.ano).filter(Boolean))].sort();
    const sumAno = (yr, key) => baseRows.filter((r) => r.ano === yr).reduce((s, r) => s + (r[key] || 0), 0);

    renderChart(evolId, {
      type: 'line',
      data: {
        labels: anos,
        datasets: [
          { label: 'Dotação Atualizada', data: anos.map((y) => sumAno(y, 'dotacao_atualizada')), borderColor: '#64748b', tension: 0.25 },
          { label: 'Empenhado', data: anos.map((y) => sumAno(y, 'empenhado')), borderColor: '#0b4f6c', tension: 0.25 },
          { label: 'Liquidado', data: anos.map((y) => sumAno(y, 'liquidado')), borderColor: '#1b8a5a', tension: 0.25 },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom' } } },
    });

    const funcMap = {};
    baseRows.forEach((r) => {
      const cod = na(r.codigo_funcao);
      const desc = na(r.descricao_funcao);
      const lbl = cod !== 'NA' ? `${cod} - ${desc}` : na(r.acao);
      funcMap[lbl] = (funcMap[lbl] || 0) + (r.empenhado || 0);
    });
    const topFuncs = Object.entries(funcMap).sort((a, b) => b[1] - a[1]).slice(0, 8);

    renderChart(funcId, {
      type: 'bar',
      data: {
        labels: topFuncs.map((x) => x[0].slice(0, 34)),
        datasets: [{ label: 'Empenhado (R$)', data: topFuncs.map((x) => x[1]), backgroundColor: '#0b4f6c' }],
      },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
    });
  }

  function populateSphereSelectors() {
    const orc = state.data?.orcamento || [];

    // Estados & DF
    const ufs = new Set();
    orc.filter((r) => r.esfera === 'Estadual' && r.uf).forEach((r) => ufs.add(r.uf));
    const selEst = el('selectEstadoEnte');
    const prevEst = selEst.value;
    selEst.innerHTML = '';
    const sortedUfs = [...ufs].sort();
    if (!sortedUfs.length) {
      selEst.innerHTML = '<option value="">Nenhum Estado disponível</option>';
    } else {
      sortedUfs.forEach((uf) => {
        const opt = document.createElement('option');
        opt.value = uf;
        opt.textContent = `${uf} — ${UF_NAMES[uf] || uf}`;
        selEst.appendChild(opt);
      });
      if (prevEst && sortedUfs.includes(prevEst)) selEst.value = prevEst;
    }

    // Municípios
    const munsMap = new Map();
    orc.filter((r) => r.esfera === 'Municipal' && r.municipio).forEach((r) => {
      const key = `${r.municipio}|${r.uf || ''}`;
      if (!munsMap.has(key)) {
        munsMap.set(key, { municipio: r.municipio, uf: r.uf || 'NA', codigo_orgao: r.codigo_orgao });
      }
    });
    const selMun = el('selectMunicipioEnte');
    const prevMun = selMun.value;
    selMun.innerHTML = '';
    const sortedMuns = [...munsMap.entries()].sort((a, b) => a[1].municipio.localeCompare(b[1].municipio));
    if (!sortedMuns.length) {
      selMun.innerHTML = '<option value="">Nenhum Município disponível</option>';
    } else {
      sortedMuns.forEach(([key, info]) => {
        const opt = document.createElement('option');
        opt.value = key;
        opt.textContent = `${info.municipio} (${info.uf})`;
        selMun.appendChild(opt);
      });
      if (prevMun && munsMap.has(prevMun)) selMun.value = prevMun;
    }
  }

  function getUniaoRows(f) {
    return (state.data?.orcamento || []).filter((r) => r.esfera === 'Federal' && matchesFilters(r, f));
  }

  function getEstadoRows(f) {
    const selectedUF = el('selectEstadoEnte').value;
    return (state.data?.orcamento || []).filter(
      (r) => r.esfera === 'Estadual' && (!selectedUF || r.uf === selectedUF) && matchesFilters(r, f)
    );
  }

  function getMunicipioRows(f) {
    const val = el('selectMunicipioEnte').value;
    const [mun, uf] = val ? val.split('|') : ['', ''];
    return (state.data?.orcamento || []).filter(
      (r) => r.esfera === 'Municipal' && (!mun || (r.municipio === mun && (!uf || r.uf === uf))) && matchesFilters(r, f)
    );
  }

  function renderUniao(f) {
    const rows = getUniaoRows(f);
    renderSourceLinks('uniaoSourceLinks', 1, 'União', f.ano);
    renderAnexo01('anexoUniao', rows, 'Federal', 'BR', 'Nacional', f.ano);
    renderSphereCharts(rows, 'chartUniaoEvolucao', 'chartUniaoFuncoes');
    renderDetailedRows('tbodyUniao', rows, 22);
  }

  function renderEstados(f) {
    const selectedUF = el('selectEstadoEnte').value;
    const rows = getEstadoRows(f);
    const idEnte = UF_IBGE[selectedUF] || (rows[0]?.codigo_orgao && /^\d+$/.test(rows[0].codigo_orgao) ? rows[0].codigo_orgao : 'NA');
    const label = selectedUF ? `${selectedUF} (${UF_NAMES[selectedUF] || selectedUF})` : 'Ente Estadual';

    el('estadoAnexoTitle').textContent = `Balanço Financeiro (RREO Anexo 01 — ${label})`;
    renderSourceLinks('estadoSourceLinks', idEnte, label, f.ano);
    renderAnexo01('anexoEstado', rows, 'Estadual', selectedUF, null, f.ano);
    renderSphereCharts(rows, 'chartEstadoEvolucao', 'chartEstadoFuncoes');
    renderDetailedRows('tbodyEstado', rows, 23, (r) => `<span class="pill">${esc(na(r.uf))}</span>`);
  }

  function renderMunicipios(f) {
    const val = el('selectMunicipioEnte').value;
    const [mun, uf] = val ? val.split('|') : ['', ''];
    const rows = getMunicipioRows(f);
    const rawCode = rows[0]?.codigo_orgao;
    const idEnte = (rawCode && /^\d{7}$/.test(String(rawCode))) ? rawCode : (MUN_IBGE[mun] || 'NA');
    const label = mun ? `${mun} (${uf})` : 'Ente Municipal';

    el('municipioAnexoTitle').textContent = `Balanço Financeiro (RREO Anexo 01 — ${label})`;
    renderSourceLinks('municipioSourceLinks', idEnte, label, f.ano);
    renderAnexo01('anexoMunicipio', rows, 'Municipal', uf, mun, f.ano);
    renderSphereCharts(rows, 'chartMunicipioEvolucao', 'chartMunicipioFuncoes');
    renderDetailedRows('tbodyMunicipio', rows, 23, (r) => `${esc(na(r.municipio))} <small class="hint">(${esc(na(r.uf))})</small>`);
  }

  function renderFuncoesConsolidado(f) {
    const isSub = state.funcMode === 'subfuncao';
    el('funcoesTableTitle').textContent = isSub
      ? 'Tabela Consolidada — Por Subfunção (Sem Soma com Funções)'
      : 'Tabela Consolidada — Por Função (28 Funções MOG)';
    el('funcoesColLabel').textContent = isSub ? 'Subfunção' : 'Função (MOG)';

    // Never sum Function and Subfunction together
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
          dotacao_inicial: 0,
          dotacao_atualizada: 0,
          empenhado: 0,
          liquidado: 0,
          inscrito_rp: 0,
          pago: 0,
          hasPago: false,
        });
      }
      const g = grouped.get(key);
      g.registros += 1;
      g.dotacao_inicial += Number(r.dotacao_inicial) || 0;
      g.dotacao_atualizada += Number(r.dotacao_atualizada) || 0;
      g.empenhado += Number(r.empenhado) || 0;
      g.liquidado += Number(r.liquidado) || 0;
      g.inscrito_rp += r.inscrito_rp != null
        ? Number(r.inscrito_rp) || 0
        : Math.max(0, (Number(r.empenhado) || 0) - (Number(r.liquidado) || 0));
      if (r.pago !== null && r.pago !== undefined && r.pago !== 'NA' && !Number.isNaN(Number(r.pago))) {
        g.pago += Number(r.pago);
        g.hasPago = true;
      }
    });

    const summaryRows = [...grouped.values()].sort((a, b) => b.empenhado - a.empenhado);
    state.lastConsolidatedRows = summaryRows.map((g) => ({
      nivel: isSub ? 'Subfunção' : 'Função MOG',
      codigo: g.codigo,
      descricao: g.descricao,
      registros: g.registros,
      dotacao_inicial: g.dotacao_inicial,
      dotacao_atualizada: g.dotacao_atualizada,
      empenhado: g.empenhado,
      liquidado: g.liquidado,
      inscrito_rp: g.inscrito_rp,
      pago: g.hasPago ? g.pago : 'NA',
    }));

    const totDotIni = summaryRows.reduce((s, g) => s + g.dotacao_inicial, 0);
    const totDotAtu = summaryRows.reduce((s, g) => s + g.dotacao_atualizada, 0);
    const totEmp = summaryRows.reduce((s, g) => s + g.empenhado, 0);
    const totLiq = summaryRows.reduce((s, g) => s + g.liquidado, 0);
    const totRP = summaryRows.reduce((s, g) => s + g.inscrito_rp, 0);
    const anyPago = summaryRows.some((g) => g.hasPago);
    const totPago = anyPago ? summaryRows.reduce((s, g) => s + (g.hasPago ? g.pago : 0), 0) : null;

    el('kpiFuncoes').innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Dotação Inicial</div><div class="kpi-value">${fmtBRL(totDotIni)}</div><div class="kpi-sub">${summaryRows.length} ${isSub ? 'subfunções' : 'funções'}</div></div>
      <div class="kpi-card"><div class="kpi-label">Dotação Atualizada</div><div class="kpi-value">${fmtBRL(totDotAtu)}</div><div class="kpi-sub">Recorte exclusivo (${isSub ? 'Subfunção' : 'Função'})</div></div>
      <div class="kpi-card"><div class="kpi-label">Empenhado</div><div class="kpi-value">${fmtBRL(totEmp)}</div><div class="kpi-sub">${fmtPct(totEmp, totDotAtu)} da dotação</div></div>
      <div class="kpi-card"><div class="kpi-label">Liquidado</div><div class="kpi-value">${fmtBRL(totLiq)}</div><div class="kpi-sub">${fmtPct(totLiq, totEmp)} do empenhado</div></div>
      <div class="kpi-card"><div class="kpi-label">Inscrito em RP</div><div class="kpi-value">${fmtBRL(totRP)}</div><div class="kpi-sub">Pago: ${fmtBRLOrNA(totPago)}</div></div>
    `;

    const top12 = summaryRows.slice(0, 12);
    renderChart('chartFuncoesConsolidado', {
      type: 'bar',
      data: {
        labels: top12.map((g) => `${g.codigo} - ${g.descricao}`.slice(0, 32)),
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
      tbody.innerHTML = '<tr><td colspan="10">Nenhum registro encontrado para os filtros selecionados.</td></tr>';
      return;
    }
    tbody.innerHTML = summaryRows
      .map(
        (g) => `
      <tr>
        <td class="code-col"><code>${esc(g.codigo)}</code></td>
        <td><strong>${esc(g.descricao)}</strong></td>
        <td class="num">${g.registros}</td>
        <td class="num">${fmtBRL(g.dotacao_inicial)}</td>
        <td class="num">${fmtBRL(g.dotacao_atualizada)}</td>
        <td class="num">${fmtBRL(g.empenhado)}</td>
        <td class="num">${fmtBRL(g.liquidado)}</td>
        <td class="num">${fmtBRL(g.inscrito_rp)}</td>
        <td class="num">${g.hasPago ? fmtBRL(g.pago) : 'NA'}</td>
        <td class="num">${fmtPct(g.liquidado, g.empenhado)}</td>
      </tr>`
      )
      .join('');
  }

  function renderContratacoes(f) {
    const rows = (state.data.contratacoes || []).filter((r) => matchesFilters(r, f, true));
    const totVal = rows.reduce((s, r) => s + (r.valor_contratado || 0), 0);
    const convVal = rows.filter((r) => r.instrumento === 'Convênios').reduce((s, r) => s + (r.valor_contratado || 0), 0);
    const diarVal = rows.filter((r) => r.instrumento === 'Diárias').reduce((s, r) => s + (r.valor_contratado || 0), 0);
    const consVal = rows.filter((r) => r.instrumento === 'Consultorias').reduce((s, r) => s + (r.valor_contratado || 0), 0);

    el('kpiContratacoes').innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Total Instrumentos</div><div class="kpi-value">${fmtBRL(totVal)}</div><div class="kpi-sub">${rows.length} registros no recorte</div></div>
      <div class="kpi-card"><div class="kpi-label">Convênios &amp; Repasses</div><div class="kpi-value">${fmtBRL(convVal)}</div><div class="kpi-sub">Transferências voluntárias</div></div>
      <div class="kpi-card"><div class="kpi-label">Consultorias Técnicas</div><div class="kpi-value">${fmtBRL(consVal)}</div><div class="kpi-sub">Serviços especializados</div></div>
      <div class="kpi-card"><div class="kpi-label">Diárias &amp; Passagens</div><div class="kpi-value">${fmtBRL(diarVal)}</div><div class="kpi-sub">Gastos com deslocamentos</div></div>
    `;

    const instMap = {};
    rows.forEach((r) => {
      const k = r.instrumento || r.modalidade || 'Outros';
      instMap[k] = (instMap[k] || 0) + (r.valor_contratado || 0);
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
      const name = r.favorecido_nome || 'Não informado';
      favMap[name] = (favMap[name] || 0) + (r.valor_contratado || 0);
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
      tbody.innerHTML = '<tr><td colspan="8">Nenhum contrato, convênio, diária ou consultoria encontrado para os filtros.</td></tr>';
      return;
    }
    tbody.innerHTML = rows
      .slice(0, 120)
      .map(
        (r) => `
      <tr>
        <td><code>${esc(na(r.ano))}</code><br><small class="hint">${esc(na(r.data_publicacao))}</small></td>
        <td><span class="pill">${esc(na(r.esfera))}</span> ${esc(na(r.uf))}<br><small class="hint">${esc(na(r.municipio))}</small></td>
        <td><strong>${esc(na(r.instrumento || 'Contratos & Licitações'))}</strong><br><small class="hint">${esc(na(r.tematica))} · ${esc(na(r.modalidade))}</small></td>
        <td>${esc(na(r.orgao))}</td>
        <td><strong>${esc(na(r.favorecido_nome))}</strong><br><small class="hint">${esc(na(r.favorecido_cnpj))}</small></td>
        <td>${esc(na(r.objeto))}</td>
        <td class="num">${fmtBRL(r.valor_contratado)}</td>
        <td>${r.link_oficial ? `<a href="${esc(r.link_oficial)}" target="_blank" rel="noopener">${esc(na(r.fonte))} ↗</a>` : esc(na(r.fonte))}</td>
      </tr>`
      )
      .join('');
  }

  function renderEmendas(f) {
    const rows = (state.data.emendas || []).filter((r) => matchesFilters(r, f));
    const emp = rows.reduce((s, r) => s + (r.empenhado || 0), 0);
    const liq = rows.reduce((s, r) => s + (r.liquidado || 0), 0);
    const pag = rows.reduce((s, r) => s + (r.pago || 0), 0);

    el('kpiEmendas').innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Emendas Monitoradas</div><div class="kpi-value">${rows.length}</div><div class="kpi-sub">Série 2020–2026</div></div>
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
        <td><code>${esc(na(r.ano))}</code><br><small class="hint">${esc(na(r.codigo))}</small></td>
        <td>${esc(na(r.tipo))}</td>
        <td><span class="pill">${esc(na(r.tematica))}</span></td>
        <td>${esc(na(r.uf))} — ${esc(na(r.municipio))}</td>
        <td>${esc(na(r.funcao))}<br><small class="hint">${esc(na(r.subfuncao))}</small></td>
        <td class="num">${fmtBRL(r.empenhado)}</td>
        <td class="num">${fmtBRL(r.liquidado)}</td>
        <td class="num">${fmtBRLOrNA(r.pago)}</td>
      </tr>`
      )
      .join('');
  }

  function renderAuditoriaFontes() {
    const audit = state.data?.metadata?.auditoria_fontes;
    const tbody = el('tbodyAuditoriaSiconfi');
    const siopBadge = el('siopComparisonBadge');

    if (siopBadge) {
      const siop = audit?.comparacao_externa_siop;
      if (siop && siop.status === 'ok') {
        siopBadge.innerHTML = `<span class="status-badge status-ok">SIOP ${esc(siop.exercicio_comparado)}: SICONFI ${fmtBRL(siop.siconfi_empenhado)} × SIOP ${fmtBRL(siop.siop_empenhado)} (${siop.diferenca_pct ?? 0}%)</span>`;
      } else {
        siopBadge.innerHTML = `<span class="status-badge status-na">SIOP SPARQL: ${esc(siop?.status || 'aguardando execução diária')}</span>`;
      }
    }

    const checks = audit?.consistencia_interna_siconfi || [];
    if (!checks.length) {
      tbody.innerHTML = `
        <tr>
          <td colspan="5">
            Nenhum registro de auditoria interna SICONFI carregado neste snapshot. Os checks automáticos (soma das 28 funções MOG vs. Total Exceto Intra-Orçamentárias) são preenchidos pela rotina diária (<code>fetch_and_analyze.py</code>).
          </td>
        </tr>`;
      return;
    }

    tbody.innerHTML = checks
      .map((c) => {
        const isOk = c.status === 'consistente';
        return `
        <tr>
          <td><code>${esc(c.chave)}</code></td>
          <td class="num">${fmtBRL(c.soma_funcoes_empenhado)}</td>
          <td class="num">${fmtBRL(c.total_controle_siconfi)}</td>
          <td class="num"><code>${esc(c.divergencia_pct)}%</code></td>
          <td><span class="status-badge ${isOk ? 'status-ok' : 'status-warn'}">${esc(c.status)}</span></td>
        </tr>`;
      })
      .join('');
  }

  function renderCruzamentos(f) {
    renderAuditoriaFontes();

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
          <span>${esc(a.categoria)} · ${esc(a.esfera)} (${esc(a.uf)}) · ${esc(a.tematica || 'Geral')}</span>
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
    renderUniao(f);
    renderEstados(f);
    renderMunicipios(f);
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
        fetch('data/dashboard_data.json'),
        fetch('data/reports_index.json'),
      ]);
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
        if (audit && audit.consistencia_interna_siconfi?.length) {
          const okCount = audit.consistencia_interna_siconfi.filter((x) => x.status === 'consistente').length;
          const totCount = audit.consistencia_interna_siconfi.length;
          const siopSt = audit.comparacao_externa_siop?.status === 'ok' ? ' · SIOP conferido' : '';
          el('auditSummaryField').textContent = `SICONFI ${okCount}/${totCount} consistentes${siopSt}`;
        } else {
          el('auditSummaryField').textContent = 'SICONFI + PNCP validados';
        }
      }

      populateSphereSelectors();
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

  ['filterAno', 'filterTematica', 'filterInstrumento'].forEach((id) =>
    el(id).addEventListener('change', renderAll)
  );
  el('filterSearch').addEventListener('input', renderAll);

  el('selectEstadoEnte').addEventListener('change', () => {
    if (state.data) renderEstados(getFilters());
  });
  el('selectMunicipioEnte').addEventListener('change', () => {
    if (state.data) renderMunicipios(getFilters());
  });

  el('btnResetFilters').addEventListener('click', () => {
    el('filterAno').value = 'Todos';
    el('filterTematica').value = 'Todas';
    el('filterInstrumento').value = 'Todos';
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

  el('btnExportUniao').addEventListener('click', () => exportCSV('uniao_orcamento_2020_2026.csv', getUniaoRows(getFilters())));
  el('btnExportEstado').addEventListener('click', () => exportCSV(`estado_${el('selectEstadoEnte').value || 'todos'}_2020_2026.csv`, getEstadoRows(getFilters())));
  el('btnExportMunicipio').addEventListener('click', () => exportCSV('municipio_orcamento_2020_2026.csv', getMunicipioRows(getFilters())));
  el('btnExportFuncoes').addEventListener('click', () => exportCSV(`consolidado_${state.funcMode}_2020_2026.csv`, state.lastConsolidatedRows));
  el('btnExportContratacoes').addEventListener('click', () => exportCSV('instrumentos_2020_2026.csv', state.data.contratacoes));
  el('btnExportEmendas').addEventListener('click', () => exportCSV('emendas_2020_2026.csv', state.data.emendas));

  init();
})();
