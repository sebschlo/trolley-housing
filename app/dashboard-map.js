const SVG_NS = 'http://www.w3.org/2000/svg';
const LONGITUDE = -77.65;
const LATITUDE = 41.13;
const LATITUDE_SCALE = 1 / Math.cos(LATITUDE * Math.PI / 180);
const DEFAULT_YAW = .17;
const DEFAULT_PITCH = Math.asin(.63);
const COLUMN_WIDTH = .068;
const COLUMN_HEIGHT = 1.58;
const ZOOM_MIN = .8;
const ZOOM_MAX = 5;

const labels = [
  [-80.08, 42.13, 'Erie', 'city'],
  [-80.00, 40.44, 'Pittsburgh', 'city'],
  [-77.86, 40.79, 'State College', 'city'],
  [-76.89, 40.27, 'Harrisburg', 'city'],
  [-76.31, 40.04, 'Lancaster', 'city'],
  [-75.67, 41.41, 'Scranton', 'city'],
  [-75.49, 40.60, 'Allentown', 'city'],
  [-75.16, 39.95, 'Philadelphia', 'city'],
  [-76.51, 42.59, 'New York', 'state'],
  [-76.53, 39.30, 'Maryland', 'state'],
  [-74.62, 40.52, 'New Jersey', 'state'],
  [-81.11, 40.54, 'Ohio', 'state'],
  [-79.39, 39.24, 'West Virginia', 'state'],
  [-80.53, 42.47, 'Lake Erie', 'water'],
  [-77.77, 43.71, 'Lake Ontario', 'water']
];

const clamp = (value, low, high) => Math.max(low, Math.min(value, high));

function svgElement(tag, attributes = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

export function outlinePath(polygons, project) {
  return polygons.map(polygon => polygon.map(ring =>
    ring.map(([x, y], index) => `${index === 0 ? 'M' : 'L'}${project(x, y).join(',')}`).join(' ') + 'Z'
  ).join(' ')).join(' ');
}

function geographicCentroid(polygons) {
  let area = 0, sumX = 0, sumY = 0;
  for (const polygon of polygons) {
    for (const [index, ring] of polygon.entries()) {
      let crossSum = 0, ringX = 0, ringY = 0;
      for (let i = 0; i < ring.length; i++) {
        const [x1, y1] = ring[i];
        const [x2, y2] = ring[(i + 1) % ring.length];
        const a = x1 - LONGITUDE, b = y1 - LATITUDE;
        const c = x2 - LONGITUDE, d = y2 - LATITUDE;
        const cross = a * d - b * c;
        crossSum += cross;
        ringX += (a + c) * cross;
        ringY += (b + d) * cross;
      }
      // Exterior rings add area and holes subtract it, regardless of winding order.
      const direction = Math.sign(crossSum) * (index === 0 ? 1 : -1);
      area += direction * crossSum;
      sumX += direction * ringX;
      sumY += direction * ringY;
    }
  }
  return area ? [LONGITUDE + sumX / (3 * area), LATITUDE + sumY / (3 * area)] : polygons[0][0][0];
}

function colorMix(start, end, weight) {
  return `color-mix(in srgb, ${start} ${100 - Math.round(100 * weight)}%, ${end})`;
}

function mapColor(ratio) {
  const strength = Math.sqrt(clamp(ratio, 0, 1));
  const breakpoint = .66;
  if (strength < breakpoint) {
    return colorMix('var(--scenario-soft)', 'var(--map-accent, var(--scenario-accent))', strength / breakpoint);
  }
  return colorMix('var(--map-accent, var(--scenario-accent))', 'var(--map-dark, var(--scenario-dark))', (strength - breakpoint) / (1 - breakpoint));
}

export function mapColorRamp() {
  const samples = [0, .025, .05, .1, .2, .35, .5, .75, 1];
  return `linear-gradient(90deg, ${samples.map(value => `${mapColor(value)} ${100 * value}%`).join(', ')})`;
}

function createProjection(width, height, tilted, yaw, pitch) {
  const widthFraction = width < 600 ? .92 : tilted ? .84 : .76;
  const horizontalFit = width * widthFraction / 5.85;
  const scale = Math.min(horizontalFit, Math.max(1,(height - 135) / (tilted ? 3.03 : 3.7)));
  const centerY = height * (width < 600 ? .5 : tilted ? .535 : .54);
  const cosine = tilted ? Math.cos(yaw) : 1;
  const sine = tilted ? Math.sin(yaw) : 0;
  const groundTilt = tilted ? Math.sin(pitch) : 1;
  const elevation = tilted ? Math.cos(pitch) / Math.cos(DEFAULT_PITCH) : 0;
  return (longitude, latitude, altitude = 0) => {
    const x = longitude - LONGITUDE;
    const y = (LATITUDE - latitude) * LATITUDE_SCALE;
    const groundX = x * cosine + y * sine;
    const groundY = (y * cosine - x * sine) * groundTilt;
    return [
      Math.round((width * .5 + scale * groundX) * 100) / 100,
      Math.round((centerY + scale * (groundY - altitude * elevation)) * 100) / 100
    ];
  };
}

function columnNode(feature, project, ratio, muted) {
  const [x, y] = feature.centroid;
  const half = COLUMN_WIDTH / 2;
  const corners = [[x-half,y-half],[x+half,y-half],[x+half,y+half],[x-half,y+half]];
  const bottom = corners.map(([longitude,latitude]) => project(longitude,latitude));
  const top = corners.map(([longitude,latitude]) => project(longitude,latitude,ratio * COLUMN_HEIGHT));
  const color = mapColor(ratio);
  const group = svgElement('g', {class: 'county-column', 'data-fips': feature.id});
  group.classList.toggle('county-muted', muted);
  const centerY = bottom.reduce((total, point) => total + point[1], 0) / bottom.length;
  // Only edges on the camera side of the footprint expose a vertical face.
  for (const [index, point] of bottom.entries()) {
    const next = (index + 1) % bottom.length;
    if ((point[1] + bottom[next][1]) / 2 <= centerY) continue;
    const fill = index % 2 ? color : colorMix(color, '#162333', .17);
    const points = [point, bottom[next], top[next], top[index]].join(' ');
    group.append(svgElement('polygon', {points,fill}));
  }
  group.append(svgElement('polygon', {points: top.join(' '), fill: colorMix(color, '#ffffff', .26)}));
  return group;
}

function labelNode([longitude, latitude, name, kind]) {
  const group = svgElement('g');
  if (kind === 'city') group.append(svgElement('circle', {r: 2, class: 'map-city-point'}));
  const text = svgElement('text', {
    class: `map-label ${kind}`,
    'data-label': name,
    x: kind === 'city' ? 6 : 0,
    y: kind === 'city' ? 12 : 0,
    'text-anchor': kind === 'city' ? 'start' : 'middle'
  });
  text.textContent = name;
  group.append(text);
  return {longitude, latitude, group};
}

export function createCountyMap(features, records, selectCounty) {
  const get = id => document.getElementById(id);
  const shell = get('mapShell');
  const svg = get('countyMap');
  const scene = get('mapScene');
  const tooltip = get('mapTooltip');
  const context = get('mapContext');
  const columnLayer = get('countyColumns');
  const outline = svgElement('path', {class: 'county-highlight', 'fill-rule': 'evenodd'});
  const tooltipTitle = document.createElement('strong');
  const tooltipValue = document.createElement('span');
  get('countyHighlights').append(outline);
  tooltip.append(tooltipTitle, tooltipValue);

  const ordered = [...features].sort((a,b) => a.name.localeCompare(b.name));
  const countyShapes = new Map(ordered.map((feature,index) => {
    const path = svgElement('path', {
      class: 'county-shape', 'data-fips': feature.id, 'fill-rule': 'evenodd',
      role: 'button', tabindex: index === 0 ? 0 : -1
    });
    get('countyPaths').append(path);
    return [feature.id, {...feature, path, centroid: geographicCentroid(feature.polygons)}];
  }));
  const mapLabels = labels.map(labelNode);
  get('mapLabels').append(...mapLabels.map(label => label.group));
  let contextFeatures = [];
  let config;
  let width = 0, height = 0;
  let zoom = 1, offsetX = 0, offsetY = 0;
  let yaw = DEFAULT_YAW, pitch = DEFAULT_PITCH;
  let orbitFrame = 0;
  let gesture;
  let moved = false;
  let activeCounty = null;
  let focusCounty = null;
  let tabCounty = ordered[0]?.id;

  function updateOutline() {
    const selected = config.selected === 'all' ? activeCounty || focusCounty : config.selected;
    const path = countyShapes.get(selected)?.path.getAttribute('d');
    outline.setAttribute('d', path || '');
  }

  function renderGeometry(project) {
    for (const {polygons,path} of contextFeatures) {
      path.setAttribute('d',outlinePath(polygons,project));
    }
    for (const {polygons,path} of countyShapes.values()) {
      path.setAttribute('d',outlinePath(polygons,project));
    }
    for (const {longitude,latitude,group} of mapLabels) {
      const [x,y] = project(longitude,latitude);
      group.setAttribute('transform', `translate(${x} ${y})`);
    }
  }

  function draw(initialGeometry = false) {
    if (!config || !width || !height) return;
    const tilted = config.mode === '3d';
    const project = createProjection(width, height, tilted, yaw, pitch);
    if (initialGeometry) renderGeometry(project);
    const columns = [];
    for (const feature of countyShapes.values()) {
      const value = config.valueFor(records.get(feature.id));
      const ratio = config.maximum ? (value ?? 0) / config.maximum : 0;
      const color = mapColor(ratio);
      const selected = config.selected === feature.id;
      const muted = config.selected !== 'all' && !selected;
      const tint = tilted ? colorMix('#f5f4f0', color, .38) : color;
      let fill = value === null ? '#e4e3dc' : tint;
      if (muted) fill = colorMix('#eceeeb', fill, .18);
      if (selected) fill = colorMix(fill, 'var(--scenario-accent)', tilted ? .46 : .24);
      feature.path.setAttribute('fill', fill);
      feature.path.setAttribute('aria-pressed', String(selected));
      feature.path.setAttribute('aria-label', `${feature.name} County, ${config.label(value)}`);
      if (tilted && ratio > 0) columns.push({feature,ratio,muted});
    }
    columns.sort((a,b) => project(...a.feature.centroid)[1] - project(...b.feature.centroid)[1]);
    columnLayer.replaceChildren(...columns.map(({feature,ratio,muted}) => columnNode(feature,project,ratio,muted)));
    svg.dataset.mode = config.mode;
    updateOutline();
  }

  function updateCamera() {
    offsetX = clamp(offsetX, -width * zoom * .7, width * zoom * .7);
    offsetY = clamp(offsetY, -height * zoom * .7, height * zoom * .7);
    const x = offsetX + width * (1 - zoom) / 2;
    const y = offsetY + height * (1 - zoom) / 2;
    scene.setAttribute('transform', `translate(${x} ${y}) scale(${zoom})`);
    get('mapZoomOut').disabled = zoom <= ZOOM_MIN;
    get('mapZoomIn').disabled = zoom >= ZOOM_MAX;
    const orbitAtDefault = config.mode !== '3d' || (yaw === DEFAULT_YAW && pitch === DEFAULT_PITCH);
    get('mapReset').disabled = zoom === 1 && offsetX === 0 && offsetY === 0 && orbitAtDefault;
  }

  function hideTooltip() {
    tooltip.hidden = true;
    activeCounty = null;
    updateOutline();
  }

  function zoomAt(multiplier, clientX, clientY) {
    const next = clamp(zoom * multiplier, ZOOM_MIN, ZOOM_MAX);
    const bounds = svg.getBoundingClientRect();
    const x = clientX === undefined ? 0 : clientX - bounds.left - width / 2;
    const y = clientY === undefined ? 0 : clientY - bounds.top - height / 2;
    offsetX = x - (x - offsetX) * next / zoom;
    offsetY = y - (y - offsetY) * next / zoom;
    zoom = next;
    hideTooltip();
    updateCamera();
  }

  function showTooltip(id, clientX, clientY) {
    const record = records.get(id);
    tooltipTitle.textContent = `${record.name} County`;
    tooltipValue.textContent = config.label(config.valueFor(record));
    tooltip.hidden = false;
    const bounds = shell.getBoundingClientRect();
    const left = clamp(clientX - bounds.left + 12, 8, bounds.width - tooltip.offsetWidth - 8);
    const top = clamp(clientY - bounds.top - tooltip.offsetHeight - 12, 8, bounds.height - tooltip.offsetHeight - 8);
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
  }

  function countyAt(target) {
    return target?.closest?.('[data-fips]')?.dataset.fips;
  }

  function setTabCounty(id) {
    countyShapes.get(tabCounty)?.path.setAttribute('tabindex', '-1');
    countyShapes.get(id)?.path.setAttribute('tabindex', '0');
    tabCounty = id;
  }

  svg.addEventListener('pointermove', event => {
    if (gesture && event.pointerId === gesture.id) {
      const dx = event.clientX - gesture.x, dy = event.clientY - gesture.y;
      if (!moved && Math.hypot(dx, dy) < 5) return;
      if (!moved) {
        svg.setPointerCapture(event.pointerId);
        svg.classList.add(gesture.orbit ? 'is-orbiting' : 'is-panning');
        moved = true;
        hideTooltip();
      }
      if (gesture.orbit) {
        yaw = (gesture.yaw + dx * .008) % (2 * Math.PI);
        pitch = clamp(gesture.pitch - dy * .006, .25, 1.35);
        if (!orbitFrame) orbitFrame = requestAnimationFrame(() => {
          orbitFrame = 0;
          draw(true);
        });
      } else {
        offsetX = gesture.offsetX + dx;
        offsetY = gesture.offsetY + dy;
      }
      updateCamera();
      return;
    }
    const id = countyAt(event.target);
    if (id) {
      activeCounty = id;
      showTooltip(id,event.clientX,event.clientY);
      updateOutline();
    } else if (activeCounty) hideTooltip();
  });

  svg.addEventListener('pointerdown', event => {
    const orbit = event.button === 1 && config.mode === '3d';
    if (!event.isPrimary || (event.button !== 0 && !orbit)) return;
    if (orbit) event.preventDefault();
    moved = false;
    gesture = {id:event.pointerId,x:event.clientX,y:event.clientY,offsetX,offsetY,orbit,yaw,pitch};
  });
  for (const type of ['mousedown','auxclick']) {
    svg.addEventListener(type, event => {
      if (event.button === 1) event.preventDefault();
    });
  }
  function endGesture(event) {
    if (gesture?.id !== event.pointerId) return;
    gesture = null;
    svg.classList.remove('is-panning','is-orbiting');
  }
  window.addEventListener('pointerup', endGesture);
  window.addEventListener('pointercancel', endGesture);
  svg.addEventListener('pointerleave', () => {
    if (activeCounty) hideTooltip();
  });
  svg.addEventListener('click', event => {
    const id = countyAt(event.target);
    if (moved && event.detail) return;
    if (id) {
      setTabCounty(id);
      selectCounty(id);
      hideTooltip();
    }
  });
  svg.addEventListener('wheel', event => {
    if (!event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    zoomAt(event.deltaY < 0 ? 1.19 : 1 / 1.19,event.clientX,event.clientY);
  }, {passive:false});
  svg.addEventListener('focusin', event => {
    const id = countyAt(event.target);
    if (!id) return;
    focusCounty = id;
    setTabCounty(id);
    updateOutline();
    if (event.target.matches(':focus-visible')) {
      const bounds = event.target.getBoundingClientRect();
      showTooltip(id, bounds.left + bounds.width / 2, bounds.top + bounds.height / 2);
    }
  });
  svg.addEventListener('focusout', () => {
    focusCounty = null;
    hideTooltip();
  });
  svg.addEventListener('keydown', event => {
    const id = countyAt(event.target);
    if (!id) return;
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      selectCounty(id);
      return;
    }
    const steps = {ArrowRight:1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1};
    const step = steps[event.key];
    if (step) {
      event.preventDefault();
      const index = ordered.findIndex(feature => feature.id === id);
      const next = ordered[(index + step + ordered.length) % ordered.length];
      countyShapes.get(next.id).path.focus();
    }
  });
  get('mapZoomIn').addEventListener('click', () => zoomAt(1.3));
  get('mapZoomOut').addEventListener('click', () => zoomAt(1 / 1.3));
  get('mapReset').addEventListener('click', () => {
    zoom = 1;
    offsetX = offsetY = 0;
    yaw = DEFAULT_YAW;
    pitch = DEFAULT_PITCH;
    hideTooltip();
    updateCamera();
    draw(true);
  });

  new ResizeObserver(([entry]) => {
    ({width,height} = entry.contentRect);
    if (!width || !height) return;
    svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    updateCamera();
    draw(true);
  }).observe(shell);

  fetch('dashboard-basemap.json')
    .then(response => response.ok ? response.json() : [])
    .then(polygons => {
      contextFeatures = polygons.map(polygons => ({
        polygons,
        path:svgElement('path', {class:'map-region', 'fill-rule':'evenodd'})
      }));
      context.append(...contextFeatures.map(feature => feature.path));
      draw(true);
    })
    .catch(error => console.warn('The regional map background could not load.',error));

  return {
    update(nextConfig) {
      const geometryChanged = config?.mode !== nextConfig.mode;
      const selectedChanged = config?.selected !== nextConfig.selected;
      config = nextConfig;
      if (selectedChanged && config.selected !== 'all') setTabCounty(config.selected);
      hideTooltip();
      draw(geometryChanged);
      if (width && height) updateCamera();
    }
  };
}

