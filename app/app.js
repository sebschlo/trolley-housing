import {createCountyMap, mapColorRamp, outlinePath} from './dashboard-map.js?v=20261201-submission';
import {renderWalkthrough} from './walkthrough.js?v=20261211-officehours2';

/* Missing Units | statewide observations plus an explicitly illustrative policy sandbox. */
(() => {
  'use strict';

  const scenarioDetails = {
    baseline: 'The baseline projects the recent county permit average over five years, counted as net homes (0.82 per permit).',
    adu: 'The model applies an annual ADU uptake rate to eligible homes, higher where a rented ADU pays and lower where it does not.',
    middle: 'The model scales Philadelphia’s conversion rate by how often a duplex pays in each county. Detached homes use the lower rate seen in Portland and Minneapolis after similar reforms. Results count homes net of the house already on the lot.',
    fees: 'The model compares fee savings with the cost of building a home in each county and applies a housing supply response.'
  };

  const rangeFactors = {
    adu: {
      manifestKey:'aduRange',
      factor:values=>`${(100*values.adu_uptake_per_year).toFixed(2)}% of eligible homes per year.`,
      rationale:{
        low:'Reflects slower uptake under tighter rules in Montgomery County, Maryland.',
        central:'Based on early uptake under Northeast ADU laws.',
        high:'Tests faster uptake, between early rates in Austin and in the Bay Area and Southern California.'
      }
    },
    middle: {
      manifestKey:'missingMiddleRange',
      factor:(values,range)=>range==='high'
        ? `Up to ${values.missing_middle_market_factor_cap}× Philadelphia’s conversion rate.`
        : `${values.missing_middle_effect_per_1k_per_year} extra conversions per 1,000 attached homes and ${values.missing_middle_detached_sites_per_1k_per_year} projects per 1,000 detached homes a year.`,
      rationale:{
        low:'Uses the smaller 2010–2018 Philadelphia effect, Minneapolis’s rate for detached homes, and Philadelphia’s 85% share of single-family-only lots statewide.',
        central:'Uses 2019–2025 Philadelphia permits for attached homes and the mean of Portland and Minneapolis for detached homes.',
        high:'Uses Portland’s rate for detached homes and a stronger response where duplexes are more financially viable.'
      }
    },
    fees: {
      manifestKey:'feesRange',
      factor:values=>`${values.fee_supply_elasticity}% more permits per 1% lower development cost.`,
      rationale:{
        low:'Uses a published U.S. housing supply estimate weighted by metro size.',
        central:'Uses the published unweighted U.S. housing supply estimate.',
        high:'Uses a stronger response from a published metro-level estimate.'
      }
    }
  };
  // Short names for the inputs ranked in meta.uncertainty (fallback: the ledger label).
  const inputNames = {
    adu_uptake_per_year:'ADU uptake rate',
    missing_middle_effect_per_1k_per_year:'Philadelphia rowhouse conversion rate',
    missing_middle_detached_sites_per_1k_per_year:'detached-home project rate',
    missing_middle_market_factor_cap:'cap on strong markets',
    missing_middle_eligible_share:'share of single-family-only lots',
    fee_supply_elasticity:'supply response to cost',
    value_sigma:'spread of site values',
    hard_cost_psf:'construction cost',
    sale_premium:'new-home price premium',
    land_share:'land cost',
    soft_share:'soft costs',
    profit:'required builder profit',
    rent_premium:'new-home rent premium',
    cap_rate:'cap rate',
    opex_share:'operating costs',
    ibc_premium:'code premium for 3+ units'
  };
  const colors = ['#eff3f5','#dce5e9','#c3d1d8','#9fb3be','#758e9d'];
  let countyList = [];
  const nf = new Intl.NumberFormat('en-US');
  const state = { scenario:'baseline', range:'central', county:'all', measure:'total', mapMeasure:'units', mapMode:'3d', sort:'desc', view:'landing', storyScenario:'adu', storyCounty:null };
  let sourceData=null;
  let records=[];
  let recordById=new Map();
  let byFips=new Map();
  let totalBaseline=0;
  let mapFeatures=[];
  let dashboardMap;
  let mapLimits;
  let trendTipTimer=null;
  let scatterTipTimer=null;
  const $ = id => document.getElementById(id);

  function policyDelta(d, scenario=state.scenario, range=state.range) {
    if(scenario==='baseline')return 0;
    // Each scenario ships its own evidence-based low and high values.
    if(range==='low')return d[scenario+'Low'];
    if(range==='high')return d[scenario+'High'];
    return d[scenario];
  }
  function totals(scenario=state.scenario, range=state.range){
    return {baseline:totalBaseline, delta:records.reduce((s,d)=>s+policyDelta(d,scenario,range),0)};
  }
  function selectedRecord(){return state.county==='all'?null:recordById.get(state.county);}
  function format(n){return nf.format(Math.round(n));}
  function renderHistorical(){
    const container=$('storyHistoricalChart');
    const series=sourceData.statewidePermitHistory||[];
    container.innerHTML='';
    const need=sourceData.meta?.housingNeedContext?.annualNeedPace||45000;
    const max=Math.max(...series.map(d=>d.units||0),need,1);
    series.forEach(point=>{
      const bar=document.createElement('span');bar.className='history-bar';
      if(point.year===2021)bar.classList.add('highlight-year');
      bar.style.height=`${Math.max(2,100*(point.units||0)/max)}%`;
      bar.setAttribute('aria-label',`${point.year}: ${format(point.units||0)} permits`);bar.setAttribute('aria-describedby','storyTrendTooltip');bar.setAttribute('role','img');bar.tabIndex=0;
      const show=(event,delay=90)=>{
        clearTimeout(trendTipTimer);
        trendTipTimer=setTimeout(()=>{
          const tooltip=$('storyTrendTooltip');tooltip.innerHTML='';
          const year=document.createElement('strong');year.textContent=String(point.year);
          const value=document.createElement('span');value.textContent=`${format(point.units||0)} permits`;
          const context=document.createElement('small');context.textContent=`Need context: ${format(need)} homes/year`;
          tooltip.append(year,value,context);tooltip.hidden=false;
          const bounds=container.parentElement.getBoundingClientRect();
          const px=event?.clientX??bounds.left+bounds.width/2, py=event?.clientY??bounds.top+20;
          tooltip.style.left=`${Math.min(Math.max(px-bounds.left+10,8),bounds.width-170)}px`;
          tooltip.style.top=`${Math.max(5,py-bounds.top-tooltip.offsetHeight-10)}px`;
        },delay);
      };
      bar.addEventListener('pointerenter',event=>show(event));
      bar.addEventListener('pointermove',event=>show(event,0));
      bar.addEventListener('pointerleave',()=>{clearTimeout(trendTipTimer);$('storyTrendTooltip').hidden=true;});
      bar.addEventListener('focus',()=>show(null,0));
      bar.addEventListener('blur',()=>{$('storyTrendTooltip').hidden=true;});
      container.appendChild(bar);
    });
    const line=$('storyDemandLine'), lineLabel=$('storyDemandLineLabel');
    const bottom=100*need/max;
    line.style.bottom=`${bottom}%`;lineLabel.style.bottom=`${bottom}%`;lineLabel.textContent=`${format(need/1000)}k/year plan pace`;
    container.setAttribute('aria-label',`Pennsylvania annual permits, ${series[0]?.year||''} to ${series.at(-1)?.year||''}. Hover or focus a bar for the value.`);
  }
  function renderStoryContext(){
    const series=sourceData.statewidePermitHistory||[];
    const philly=sourceData.philadelphiaPermitHistory||[];
    const state2021=series.find(d=>d.year===2021)?.units||0;
    const philly2021=philly.find(d=>d.year===2021)?.units||0;
    const state2025=series.find(d=>d.year===2025)?.units||0;
    $('story2021State').textContent=format(state2021);
    $('story2021Philly').textContent=`${format(philly2021)} (${state2021?`${(100*philly2021/state2021).toFixed(0)}%`:''})`;
    $('story2025State').textContent=format(state2025);
    $('storyDemandNeed').textContent=format(sourceData.meta?.housingNeedContext?.unitsNeededBy2035||450000);
    const sum=key=>records.reduce((total,d)=>total+(Number(d[key])||0),0);
    const homes=sum('housingUnits');
    const shares={
      sf:100*(sum('sfDetached')+sum('sfAttached'))/homes,
      smallMulti:100*sum('units2to4')/homes,
      older:100*records.reduce((total,d)=>total+(Number(d.sharePre1980)||0)*(Number(d.housingUnits)||0),0)/homes,
    };
    [['sf',shares.sf],['smallMulti',shares.smallMulti],['older',shares.older]].forEach(([key,value])=>{
      $(`story${key==='sf'?'Sf':key==='smallMulti'?'SmallMulti':'Older'}Share`).textContent=`${value.toFixed(0)}%`;
      $(`story${key==='sf'?'Sf':key==='smallMulti'?'SmallMulti':'Older'}Bar`).style.width=`${value}%`;
    });
    renderStoryScatter();
  }
  function renderStoryScatter(){
    const svg=$('storyRelationshipChart');
    const points=records.filter(d=>Number.isFinite(d.hpiGrowth2019to2024)&&Number.isFinite(d.permitsPer1k));
    $('storyHpiCoverage').textContent=String(points.length);
    svg.innerHTML='';
    if(!points.length)return;
    const ns='http://www.w3.org/2000/svg', W=620,H=330,m={left:58,right:18,top:18,bottom:54};
    const xs=points.map(d=>d.hpiGrowth2019to2024*100),ys=points.map(d=>d.permitsPer1k);
    const x0=Math.floor(Math.min(...xs)/10)*10,x1=Math.ceil(Math.max(...xs)/10)*10;
    const y0=0,y1=Math.ceil(Math.max(...ys));
    const x=(v)=>m.left+(v-x0)/(x1-x0||1)*(W-m.left-m.right);
    const y=(v)=>H-m.bottom-(v-y0)/(y1-y0||1)*(H-m.top-m.bottom);
    const add=(tag,attrs={},label)=>{const node=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>node.setAttribute(k,v));if(label!==undefined)node.textContent=label;svg.appendChild(node);return node;};
    for(let i=0;i<=4;i++){
      const xv=x0+(x1-x0)*i/4;
      add('line',{x1:x(xv),x2:x(xv),y1:m.top,y2:H-m.bottom,class:'scatter-grid'});
      add('text',{x:x(xv),y:H-m.bottom+18,'text-anchor':'middle',class:'scatter-tick'},`${xv.toFixed(0)}%`);
      const yv=y1*i/4;
      add('line',{x1:m.left,x2:W-m.right,y1:y(yv),y2:y(yv),class:'scatter-grid'});
      add('text',{x:m.left-9,y:y(yv)+4,'text-anchor':'end',class:'scatter-tick'},yv.toFixed(0));
    }
    add('line',{x1:m.left,x2:W-m.right,y1:H-m.bottom,y2:H-m.bottom,class:'scatter-axis'});
    add('line',{x1:m.left,x2:m.left,y1:m.top,y2:H-m.bottom,class:'scatter-axis'});
      add('text',{x:(m.left+W-m.right)/2,y:H-9,'text-anchor':'middle',class:'scatter-label'},'FHFA home price growth, 2019 to 2024');
    add('text',{x:15,y:(m.top+H-m.bottom)/2,'text-anchor':'middle',transform:`rotate(-90 15 ${(m.top+H-m.bottom)/2})`,class:'scatter-label'},'Annual permits per 1,000 homes');
    points.forEach(d=>{
      const circle=add('circle',{cx:x(d.hpiGrowth2019to2024*100),cy:y(d.permitsPer1k),r:5,class:'story-scatter-point',tabindex:0,role:'img','aria-label':`${d.name} County: ${(100*d.hpiGrowth2019to2024).toFixed(1)} percent home price growth, ${d.permitsPer1k.toFixed(1)} permits per 1,000 homes`,'aria-describedby':'storyScatterTooltip'});
      const tooltip=$('storyScatterTooltip'),figure=tooltip.parentElement;
      const position=(clientX,clientY)=>{
        const bounds=figure.getBoundingClientRect();
        tooltip.style.left=`${Math.min(Math.max(clientX-bounds.left+10,8),bounds.width-190)}px`;
        tooltip.style.top=`${Math.max(8,clientY-bounds.top-tooltip.offsetHeight-10)}px`;
      };
      const show=(clientX,clientY,delay=0)=>{
        clearTimeout(scatterTipTimer);
        scatterTipTimer=setTimeout(()=>{
          tooltip.innerHTML='';
          const county=document.createElement('strong');county.textContent=`${d.name} County`;
          const price=document.createElement('span');price.textContent=`Home prices +${(100*d.hpiGrowth2019to2024).toFixed(1)}%`;
          const permits=document.createElement('small');permits.textContent=`${d.permitsPer1k.toFixed(1)} permits per 1,000 homes`;
          tooltip.append(county,price,permits);tooltip.hidden=false;position(clientX,clientY);
        },delay);
      };
      const hide=()=>{clearTimeout(scatterTipTimer);tooltip.hidden=true;};
      circle.addEventListener('pointerenter',event=>show(event.clientX,event.clientY,75));
      circle.addEventListener('pointermove',event=>{if(!tooltip.hidden)position(event.clientX,event.clientY);});
      circle.addEventListener('pointerleave',hide);
      circle.addEventListener('focus',()=>{const bounds=circle.getBoundingClientRect();show(bounds.left+bounds.width/2,bounds.top,0);});
      circle.addEventListener('blur',hide);
    });
  }
  function renderStory(){
    const chart=$('storyScenarioChart');chart.innerHTML='';
    const entries=[['adu','ADU legalization'],['middle','Missing middle'],['fees','Lower fees']];
    const values=entries.map(([scenario])=>totals(scenario,'central').delta);
    const amountByScenario=Object.fromEntries(entries.map(([scenario],index)=>[scenario,values[index]]));
    $('storyScenarioInsight').textContent=`In the central five-year case, missing middle adds ${format(amountByScenario.middle)} net homes, ADUs add ${format(amountByScenario.adu)}, and lower fees add ${format(amountByScenario.fees)}.`;
    const joint=sourceData.meta?.uncertainty?.joint;
    if(joint?.adu&&joint?.middle&&joint?.fees){
      const range=entries.map(([scenario])=>`${format(joint[scenario].p10)}–${format(joint[scenario].p90)}`);
      $('storyScenarioRange').hidden=false;
      $('storyScenarioRange').textContent=`When all uncertain inputs vary together, the ranges are about ${range[0]} for ADUs, ${range[1]} for missing middle, and ${range[2]} for lower fees. The missing-middle and ADU ranges overlap. The fee cut adds the fewest homes.`;
    }

    const {baselineRange,netHomes}=sourceData.meta||{};
    const thousands=value=>format(Math.round(value/1000)*1000);
    if(baselineRange&&netHomes){
      $('storyBaselineRange').textContent=`At ${netHomes.perPermit} net homes per permit, that is about ${thousands(netHomes.baseline)} net homes; past five-year misses with this method put it between about ${thousands(baselineRange.low)} and ${thousands(baselineRange.high)}.`;
    }
    const max=Math.max(...values,1);
    entries.forEach(([scenario,label],index)=>{
      const value=values[index];
      const row=document.createElement('button');row.type='button';row.className=`story-chart-row story-${scenario}`+(state.storyScenario===scenario?' selected':'');
      row.setAttribute('aria-pressed',String(state.storyScenario===scenario));row.setAttribute('aria-label',`${label}, ${format(value)} additional net homes in the central estimate`);
      const name=document.createElement('span');name.className='story-chart-name';name.textContent=label;
      const track=document.createElement('span');track.className='story-chart-track';
      const bar=document.createElement('span');bar.className='story-chart-bar';bar.style.width=`${100*value/max}%`;track.appendChild(bar);
      const amount=document.createElement('strong');amount.className='story-chart-amount';amount.textContent=format(value);
      row.append(name,track,amount);row.addEventListener('click',()=>{state.storyScenario=scenario;renderStory();});chart.appendChild(row);
    });
    const active=entries.find(([scenario])=>scenario===state.storyScenario)||entries[0];
    $('storyChartSelection').textContent=active[1]+' · additional units';
    $('storyChartValue').textContent=format(totals(active[0],'central').delta);
  }
  function updateMain(){
    $('dashboardView').dataset.scenario=state.scenario;
    const {delta}=totals();
    $('kpiBaseline').textContent=format(totalBaseline);
    const baseRange=sourceData.meta?.baselineRange;
    if(baseRange)$('kpiBaselineLabel').textContent=`Baseline net homes (past range ${Math.round(baseRange.low/1000)}k–${Math.round(baseRange.high/1000)}k)`;
    $('kpiAdditional').textContent=delta? `+${format(delta)}` : '0';
    $('kpiPercent').textContent=`${(100*delta/totalBaseline).toFixed(1)}%`;
    updateRangeExplanation();
    updateCounty();
    renderChart();
    renderDashboardMap();
    renderStory();
  }

  function stockShare(record, delta){
    return record.housingUnits>0 ? 100*delta/record.housingUnits : null;
  }

  function formatStockShare(value){
    if(value===null)return 'Unavailable';
    if(value>0&&value<.01)return '<0.01%';
    return `${nf.format(Number(value.toFixed(2)))}%`;
  }

  function updateRangeExplanation(){
    const explanation=rangeFactors[state.scenario];
    const manifest=sourceData.meta?.assumptions;
    const values=state.range==='central' ? manifest?.values : manifest?.[explanation?.manifestKey]?.[state.range];
    const factor=explanation&&values ? explanation.factor(values,state.range) : '';
    const rationale=explanation?.rationale[state.range] ?? 'Choose a reform to see the assumption behind each estimate.';
    $('rangeFactor').textContent=factor;
    $('rangeRationale').textContent=rationale;
    $('countyNarrative').textContent=explanation
      ? [scenarioDetails[state.scenario],factor,rationale,countyFactorNote(selectedRecord())].filter(Boolean).join(' ')
      : [scenarioDetails.baseline,countyFactorNote(selectedRecord())].filter(Boolean).join(' ');
    const joint=sourceData.meta?.uncertainty;
    const q=joint?.joint?.[state.scenario];
    $('rangeJoint').hidden=!q;
    if(q){
      const drivers=(joint.ranking[state.scenario]||[]).slice(0,3).map(r=>inputNames[r.input]||r.label);
      $('rangeJoint').textContent=`All uncertain inputs varied together: ${format(q.p10)} to ${format(q.p90)} statewide (10th to 90th percentile). Moves it most: ${drivers.join(', ')}.`;
    }
  }

  function countyFactorNote(record){
    if(!record)return '';
    const notes=[];
    const typeSentence={
      'Philadelphia':'Philadelphia is its own county type.',
      'Allegheny':'Allegheny is its own county type.',
      'Philly suburbs':`${record.name} is one of the four Philadelphia suburbs.`,
      'Other urban':`${record.name} is an urban county (291 or more people per square mile).`,
      'Rural':`${record.name} is a rural county (fewer than 291 people per square mile).`
    }[record.countyType];
    if(typeSentence)notes.push(typeSentence);
    if(state.scenario==='baseline'&&record.baselineLow!=null)notes.push(`Past five-year misses for similar counties put its baseline between ${format(record.baselineLow)} and ${format(record.baselineHigh)}.`);
    if(state.scenario==='adu'&&record.aduMarketFactor!=null)notes.push(`Its ADU rate is ${record.aduMarketFactor.toFixed(2)}× the statewide rate, from how often a rented ADU pays here.`);
    if(state.scenario==='middle'&&record.middleMarketFactor!=null){
      const {values,missingMiddleRange}=sourceData.meta.assumptions;
      const cap=(state.range==='central'?values:missingMiddleRange[state.range]).missing_middle_market_factor_cap;
      const factor=record.middleMarketFactor;
      notes.push(`It converts at ${factor<.01?'under 0.01':Math.min(factor,cap).toFixed(2)} times Philadelphia’s rate${factor>cap?`, the cap in the ${state.range} case`:''}, from how often a duplex pays here.`);
      if(record.middleEligibleShare!=null)notes.push(`Measured zoning puts ${Math.round(100*record.middleEligibleShare)}% of its single family lots in single-family-only districts.`);
    }
    return notes.join(' ');
  }

  function updateCounty(){
    const record=selectedRecord();
    const delta=record ? policyDelta(record) : 0;
    $('countyMetrics').hidden=!record;
    $('countyPrompt').hidden=!!record;
    $('countyEstimateDetails').hidden=!record;
    $('detailBase').textContent=record ? format(record.baseline) : '0';
    $('detailForecast').textContent=record ? format(record.baseline+delta) : '0';
    $('detailNet').textContent=delta ? `+${format(delta)}` : '0';
    $('detailStockShare').textContent=record ? formatStockShare(stockShare(record,delta)) : '0%';
    $('countySelect').value=state.county;
  }
  function countyMetric(record){
    const delta=policyDelta(record);
    if(state.measure==='units')return delta;
    if(state.measure==='share')return record.baseline?100*delta/record.baseline:0;
    return record.baseline+delta;
  }
  function countyMetricLabel(value){
    if(state.measure==='share')return `${value.toFixed(1)}%`;
    if(state.measure==='units')return state.scenario==='baseline'?'0 units':`${format(value)} units`;
    return `${format(value)} net homes`;
  }
  function renderChart(){
    const chart=$('countyComparisonChart');chart.innerHTML='';
    const measures={units:'Additional units',share:'Added units as % of baseline',total:'Five year net homes'};
    const sorted=[...records].sort((a,b)=>{
      const difference=countyMetric(a)-countyMetric(b);
      return (state.sort==='asc'?difference:-difference)||a.name.localeCompare(b.name);
    });
    const max=Math.max(...sorted.map(countyMetric),1);
    const axisFormat=value=>state.measure==='share'?`${value.toFixed(0)}%`:nf.format(Math.round(value));
    const tickValues=[max,max*.75,max*.5,max*.25,0];
    ['chartAxisLeft','chartAxisRight'].forEach(id=>{
      const axis=$(id);axis.innerHTML='';
      tickValues.forEach(value=>{const tick=document.createElement('span');tick.textContent=axisFormat(value);axis.appendChild(tick);});
    });
    sorted.forEach(record=>{
      const value=countyMetric(record);
      const row=document.createElement('button');row.type='button';row.className='county-bar'+(state.county===record.id?' selected':'');
      row.setAttribute('aria-label',`${record.name} County, ${countyMetricLabel(value)}`);row.setAttribute('aria-pressed',String(state.county===record.id));
      row.title=`${record.name} County · ${countyMetricLabel(value)}`;
      const track=document.createElement('span');track.className='county-bar-track';
      const bar=document.createElement('span');bar.className='county-bar-fill';bar.style.height=`${Math.max(value>0?2:0,100*value/max)}%`;track.appendChild(bar);
      const tip=document.createElement('span');tip.className='county-bar-tip';
      const county=document.createElement('strong');county.textContent=`${record.name} County`;
      const amount=document.createElement('small');amount.textContent=countyMetricLabel(value);
      tip.append(county,amount);row.append(track,tip);row.addEventListener('click',()=>{
        selectCounty(record.id);
        setStatisticsOpen(false,true);
      });chart.appendChild(row);
    });
    $('countyChartSummary').textContent=`${measures[state.measure]} · ${state.sort==='desc'?'highest':'lowest'} first`;
    document.querySelectorAll('[data-measure]').forEach(button=>{
      const active=button.dataset.measure===state.measure;
      button.classList.toggle('active',active);
      button.setAttribute('aria-pressed',String(active));
    });
  }
  function setStatisticsOpen(open,returnFocus=false){
    const toggle=$('statisticsToggle');
    if(returnFocus)toggle.focus();
    toggle.setAttribute('aria-expanded',String(open));
    $('statisticsSlide').inert=!open;
    $('dashboardView').classList.toggle('statistics-open',open);
  }

  function selectCounty(id){
    state.county=id;
    updateRangeExplanation();
    updateCounty();
    renderChart();
    renderDashboardMap();
  }

  // County geometries are bundled from the 2024 Census cartographic boundaries.
  function geoJsonToFeatures(geo){
    const f=geo.features.filter(feature => String(feature.id ?? feature.properties?.GEOID ?? '').startsWith('42'));
    if(f.length!==67)throw new Error(`Expected 67 PA counties, received ${f.length}`);
    const coords=f.flatMap(feature=>{
      const geometry=feature.geometry;
      return geometry.type==='Polygon'?geometry.coordinates.flat():geometry.coordinates.flat(2);
    });
    const xs=coords.map(c=>c[0]),ys=coords.map(c=>c[1]);
    const minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys);
    const xFactor=Math.cos(41*Math.PI/180);
    const usableWidth=(maxX-minX)*xFactor, usableHeight=maxY-minY;
    const scale=Math.min(712/usableWidth,300/usableHeight);
    const padX=(760-usableWidth*scale)/2, padY=(355-usableHeight*scale)/2;
    const project=(x,y)=>[(padX+(x-minX)*xFactor*scale).toFixed(2),(padY+(maxY-y)*scale).toFixed(2)];
    return f.map(feature=>{
      const id=String(feature.id ?? feature.properties?.GEOID);
      const geometry=feature.geometry;
      const multi=geometry.type==='Polygon'?[geometry.coordinates]:geometry.coordinates;
      return {id,name:byFips.get(id)?.name||feature.properties?.NAME||id,polygons:multi,path:outlinePath(multi,project)};
    });
  }
  function loadMap(){
    mapFeatures=geoJsonToFeatures(sourceData.countyBoundaries);
    dashboardMap=createCountyMap(mapFeatures,recordById,selectCounty);
    renderDashboardMap();
    renderStoryMap();
    renderCoverMap();
  }
  function renderCoverMap(){
    const group=$('coverCountyPaths');group.innerHTML='';
    const ordered=records.map(d=>d.permitsPer1k||0).sort((a,b)=>a-b);
    const thresholds=[.2,.4,.6,.8].map(q=>ordered[Math.floor((ordered.length-1)*q)]);
    const palette=['#d7e4ea','#bdd3dc','#9bbdca','#79aabb','#548ea5'];
    mapFeatures.forEach(feature=>{
      const record=recordById.get(feature.id);if(!record)return;
      const path=document.createElementNS('http://www.w3.org/2000/svg','path');
      const bin=thresholds.findIndex(cut=>record.permitsPer1k<=cut);
      path.setAttribute('d',feature.path);path.setAttribute('class','cover-county-shape');
      path.setAttribute('fill',palette[bin<0?4:bin]);group.appendChild(path);
    });
  }
  function getMapLimits(){
    let baseline=0, units=0, share=0;
    for(const record of records){
      baseline=Math.max(baseline,record.baseline);
      for(const scenario of ['adu','middle','fees']){
        for(const range of ['low','central','high']){
          const delta=policyDelta(record,scenario,range);
          units=Math.max(units,delta);
          share=Math.max(share,stockShare(record,delta)??0);
        }
      }
    }
    return {baseline:Math.ceil(baseline/1000)*1000,units:Math.ceil(units/1000)*1000,share:Math.ceil(share*4)/4};
  }

  function renderDashboardMap(){
    const baseline=state.scenario==='baseline';
    const percent=state.mapMeasure==='share';
    const maximum=percent ? (baseline ? 0 : mapLimits.share) : (baseline ? mapLimits.baseline : mapLimits.units);
    const valueFor=record=>{
      if(percent)return stockShare(record,policyDelta(record));
      return baseline ? record.baseline : policyDelta(record);
    };
    const formatValue=percent ? formatStockShare : format;
    const unit=percent ? 'of existing housing stock' : (baseline ? 'baseline net homes' : 'estimated additional homes');

    dashboardMap?.update({
      mode:state.mapMode,
      selected:state.county,
      maximum,
      valueFor,
      label:value=>value===null ? 'Housing stock unavailable' : `${formatValue(value)} ${unit}`
    });
    $('legendTitle').textContent=percent ? 'Increase vs. housing stock' : (baseline ? 'Baseline net homes per county' : 'Additional units per county');
    $('mapLegendScale').hidden=maximum===0;
    $('legendMiddle').textContent=formatValue(maximum/2);
    $('legendEnd').textContent=formatValue(maximum);
    $('mapLegendRamp').style.background=mapColorRamp();
    $('legendNote').textContent=maximum===0
      ? 'Existing policy adds no units.'
      : state.mapMode==='3d' ? 'Column height and color' : 'County fill color';
    $('legendNote').title=percent ? 'Five-year estimated additions divided by existing housing units.' : '';
    $('legendStart').textContent=percent ? '0%' : '0';
  }

  function renderStoryMap(){
    const group=$('storyCountyPaths');group.innerHTML='';
    const ordered=records.map(d=>d.permitsPer1k||0).sort((a,b)=>a-b);
    const thresholds=[.2,.4,.6,.8].map(q=>ordered[Math.floor((ordered.length-1)*q)]);
    mapFeatures.forEach(feature=>{
      const d=recordById.get(feature.id);if(!d)return;
      const path=document.createElementNS('http://www.w3.org/2000/svg','path');
      path.setAttribute('d',feature.path);path.setAttribute('class','story-county-shape');
      const bin=thresholds.findIndex(cut=>d.permitsPer1k<=cut);
      path.setAttribute('fill',colors[bin<0?4:bin]);path.setAttribute('tabindex','0');path.setAttribute('role','button');
      path.setAttribute('aria-pressed',String(state.storyCounty===d.id));
      path.setAttribute('aria-label',`${d.name} County, ${d.permitsPer1k.toFixed(1)} annual permits per 1,000 homes`);
      const title=document.createElementNS('http://www.w3.org/2000/svg','title');
      title.textContent=`${d.name} County · ${d.permitsPer1k.toFixed(1)} permits per 1,000 homes`;
      path.appendChild(title);
      const select=()=>{state.storyCounty=d.id;$('storyMapReadout').textContent=`${d.name} County · ${d.permitsPer1k.toFixed(1)} annual permits per 1,000 existing homes · 2022 to 2025 average`;renderStoryMap();};
      path.addEventListener('click',select);path.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();select();}});
      group.appendChild(path);
    });
    const selected=state.storyCounty;
    const outlineGroup=$('storyCountyHighlights');outlineGroup.innerHTML='';
    const feature=mapFeatures.find(f=>f.id===selected);
    if(feature){const path=document.createElementNS('http://www.w3.org/2000/svg','path');path.setAttribute('d',feature.path);path.setAttribute('class','county-highlight');outlineGroup.appendChild(path);}
  }

  function updateControlState(){
    document.querySelectorAll('button[data-scenario]').forEach(b=>{
      const active=b.dataset.scenario===state.scenario;b.classList.toggle('active',active);b.setAttribute('aria-checked',String(active));
    });
    for(const [attribute,value] of [['range',state.range],['map-measure',state.mapMeasure],['map-mode',state.mapMode]]){
      document.querySelectorAll(`button[data-${attribute}]`).forEach(button=>{
        const active=button.getAttribute(`data-${attribute}`)===value;
        button.classList.toggle('active',active);
        button.setAttribute('aria-pressed',String(active));
      });
    }
  }
  function switchView(view){
    state.view=view;
    document.body.dataset.view=view;
    const ids={landing:'landingView',dashboard:'dashboardView',method:'methodView',sources:'sourcesView'};
    Object.entries(ids).forEach(([k,id])=>$(id).hidden=k!==view);
    document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===view));
    window.scrollTo({top:0,behavior:'instant'});
  }
  function exportCSV(){
    const headers=['county_fips','county','baseline_2022_2025_average_x5','adu_sensitivity_additional','missing_middle_sensitivity_additional','fee_reduction_sensitivity_additional','active_scenario','active_scenario_5yr','additional_units','sensitivity_case','data_status'];
    const quote=v=>'"'+String(v).replaceAll('"','""')+'"';
    const lines=[headers.join(',')];
    records.forEach(d=>{
      const active=policyDelta(d), row=[d.id,d.name,d.baseline,d.adu,d.middle,d.fees,state.scenario,d.baseline+active,active,state.range,'observed and derived inputs; illustrative policy assumptions'];
      lines.push(row.map(quote).join(','));
    });
    const blob=new Blob([lines.join('\r\n')],{type:'text/csv;charset=utf-8;'});
    const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=`missing-units-demo-${state.scenario}.csv`;
    document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),500);
  }
  async function initialize(){
    const response=await fetch('dashboard-data.json');
    if(!response.ok)throw new Error('Dashboard data are missing. Run the documented data download and build commands.');
    sourceData=await response.json();
    $('rangeInfo').dataset.tooltip=$('rangeHelp').textContent;
    if(sourceData.schemaVersion!==1||sourceData.records?.length!==67)throw new Error('Dashboard data file has an unsupported schema or incomplete county coverage.');
    records=sourceData.records;
    recordById=new Map(records.map(d=>[d.id,d]));
    byFips=new Map(records.map(d=>[d.id,d]));
    countyList=records.map(({id,name})=>({id,name})).sort((a,b)=>a.name.localeCompare(b.name));
    totalBaseline=records.reduce((sum,d)=>sum+d.baseline,0);
    renderWalkthrough($('methodWalkthrough'),sourceData);
    mapLimits=getMapLimits();
    countyList.forEach(c=>{const option=document.createElement('option');option.value=c.id;option.textContent=c.name+' County';$('countySelect').appendChild(option);});
    document.querySelectorAll('button[data-scenario]').forEach(b=>b.addEventListener('click',()=>{state.scenario=b.dataset.scenario;updateControlState();updateMain();}));
    document.querySelectorAll('[data-range]').forEach(b=>b.addEventListener('click',()=>{state.range=b.dataset.range;updateControlState();updateMain();}));
    document.querySelectorAll('[data-map-measure]').forEach(button=>button.addEventListener('click',()=>{
      state.mapMeasure=button.dataset.mapMeasure;
      updateControlState();
      renderDashboardMap();
    }));
    document.querySelectorAll('[data-map-mode]').forEach(button=>button.addEventListener('click',()=>{
      state.mapMode=button.dataset.mapMode;
      updateControlState();
      renderDashboardMap();
    }));
    const statisticsToggle=$('statisticsToggle');
    statisticsToggle.addEventListener('click',()=>setStatisticsOpen(statisticsToggle.getAttribute('aria-expanded')==='false'));
    $('statisticsClose').addEventListener('click',()=>setStatisticsOpen(false,true));
    document.addEventListener('keydown',event=>{
      if(event.key==='Escape'&&state.view==='dashboard'&&statisticsToggle.getAttribute('aria-expanded')==='true'){
        event.preventDefault();
        setStatisticsOpen(false,$('statisticsPanel').contains(document.activeElement));
      }
    });
    $('countySelect').addEventListener('change',e=>selectCounty(e.target.value));
    document.querySelectorAll('[data-measure]').forEach(button=>button.addEventListener('click',()=>{state.measure=button.dataset.measure;renderChart();}));
    $('countyChartSort').addEventListener('change',event=>{state.sort=event.target.value;renderChart();});
    document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>switchView(b.dataset.view)));
    document.querySelectorAll('[data-go]').forEach(b=>b.addEventListener('click',()=>switchView(b.dataset.go)));
    $('exportCsv').addEventListener('click',exportCSV);
    updateControlState();updateMain();loadMap();renderHistorical();renderStoryContext();switchView('landing');
  }
  document.addEventListener('DOMContentLoaded',initialize);
})();
