import { useState, useEffect, useRef, useCallback } from 'react';
import { Battery3D } from './components/Battery3D';
import { LiveCharts } from './components/LiveCharts';

interface TelemetryPoint {
  timeLabel: string;
  Cell_1: number;
  Cell_2: number;
  Cell_3: number;
  Cell_4: number;
}

interface LogItem {
  time: string;
  state: 'NORMAL' | 'WARNING' | 'TRIP';
  message: string;
}

export default function App() {
  const [activeTab, setActiveTab] = useState<'home' | 'dashboard'>('home');
  const [piIP, setPiIP] = useState<string>(() => localStorage.getItem('pi_ip') || '10.34.67.56');
  const [connected, setConnected] = useState<boolean>(false);
  const [voltages, setVoltages] = useState<number[]>([3.8, 3.8, 3.8, 3.8]);
  const [state, setState] = useState<'NORMAL' | 'WARNING' | 'TRIP'>('NORMAL');
  const [anomalyScore, setAnomalyScore] = useState<number>(0.0);
  const [confidence, setConfidence] = useState<number>(0.0);
  const [relayState, setRelayState] = useState<number>(0);
  const [ruleTrip, setRuleTrip] = useState<boolean>(false);
  const [tripReason, setTripReason] = useState<string>('');
  const [soh, setSoh] = useState<number>(100.0);
  const [culpritCell, setCulpritCell] = useState<number>(0);
  const [contributions, setContributions] = useState<number[]>([0.25, 0.25, 0.25, 0.25]);
  const [history, setHistory] = useState<TelemetryPoint[]>([]);
  const [logs, setLogs] = useState<LogItem[]>([]);
  const socketRef = useRef<WebSocket | null>(null);

  const addLog = useCallback((s: 'NORMAL' | 'WARNING' | 'TRIP', msg: string) => {
    const t = new Date().toLocaleTimeString('en-GB');
    setLogs(prev => [{ time: t, state: s, message: msg }, ...prev].slice(0, 15));
  }, []);

  const connect = useCallback(() => {
    if (socketRef.current) {
      socketRef.current.onopen = socketRef.current.onmessage =
        socketRef.current.onclose = socketRef.current.onerror = null;
      socketRef.current.close();
    }
    const isTunnel = piIP.includes('.') && !/^[0-9.]+$/.test(piIP);
    const wsUrl = isTunnel
      ? `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${piIP}`
      : `ws://${piIP}:8765`;

    addLog('NORMAL', `Connecting → ${wsUrl}`);
    const ws = new WebSocket(wsUrl);
    socketRef.current = ws;

    ws.onopen = () => { setConnected(true); addLog('NORMAL', 'Edge AI server connected.'); };
    ws.onmessage = (ev) => {
      try {
        const d = JSON.parse(ev.data);
        setVoltages(d.voltages);
        setState(d.state);
        setAnomalyScore(d.anomaly_score);
        setConfidence(d.confidence);
        setRelayState(d.relay);
        setRuleTrip(d.rule_trip);
        setTripReason(d.trip_reason || '');
        setSoh(d.soh ?? 100.0);
        setCulpritCell(d.culprit_cell ?? 0);
        setContributions(d.contributions ?? [0.25, 0.25, 0.25, 0.25]);
        const t = new Date().toLocaleTimeString('en-GB');
        setHistory(prev => {
          const n = [...prev, { timeLabel: t, Cell_1: d.voltages[0], Cell_2: d.voltages[1], Cell_3: d.voltages[2], Cell_4: d.voltages[3] }];
          return n.length > 30 ? n.slice(-30) : n;
        });
        if (d.rule_trip && d.trip_reason) addLog('TRIP', `[SAFETY TRIP] ${d.trip_reason}`);
        else if (d.state === 'TRIP') addLog('TRIP', 'AI TRIP — Pack isolated by Isolation Forest.');
        else if (d.state === 'WARNING') addLog('WARNING', 'Elevated anomaly score — scan rate doubled.');
      } catch { /* ignore */ }
    };
    ws.onclose = () => { setConnected(false); addLog('WARNING', 'Socket closed.'); };
    ws.onerror = () => { setConnected(false); addLog('TRIP', 'WebSocket error — check Pi IP and server.'); };
  }, [piIP, addLog]);

  useEffect(() => {
    connect();
    return () => {
      if (socketRef.current) {
        socketRef.current.onopen = socketRef.current.onmessage =
          socketRef.current.onclose = socketRef.current.onerror = null;
        socketRef.current.close();
      }
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* Derived */
  const avgV   = voltages.reduce((a, b) => a + b, 0) / voltages.length;
  const maxV   = Math.max(...voltages);
  const minV   = Math.min(...voltages);
  const delta  = maxV - minV;
  const estTemp = (delta * 45).toFixed(1);

  let sohColor = '#016fb9'; let sohTag = 'Excellent';
  if (soh < 85)      { sohColor = '#dc2626'; sohTag = 'Degraded'; }
  else if (soh < 95) { sohColor = '#d97706'; sohTag = 'Imbalanced'; }

  const sc = state.toLowerCase();

  return (
    <>
      {/* ── Navbar ──────────────────────────────────────── */}
      <nav className="navbar">
        <div className="navbar-inner">
          <div className="brand">
            <div className="brand-name">AegisCell BMS</div>
          </div>

          {/* Navigation Tabs */}
          <div className="nav-tabs">
            <button
              className={`tab-btn ${activeTab === 'home' ? 'active' : ''}`}
              onClick={() => setActiveTab('home')}
            >
              Home
            </button>
            <button
              className={`tab-btn ${activeTab === 'dashboard' ? 'active' : ''}`}
              onClick={() => setActiveTab('dashboard')}
            >
              Live Monitor
            </button>
          </div>

          <div className="connect-widget">
            {connected && <div className="live-badge"><span className="ldot" /> Live</div>}
            <div className="ip-bar">
              <input
                type="text"
                value={piIP}
                onChange={e => setPiIP(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && connect()}
                placeholder="Raspberry Pi IP address"
              />
              <button
                className={`connect-btn ${connected ? 'active' : 'idle'}`}
                onClick={connect}
              >
                {connected ? '● Connected' : 'Connect'}
              </button>
            </div>
            <div className={`status-chip ${sc}`}>
              <span className="dot" />
              {state}
            </div>
          </div>
        </div>
      </nav>

      {/* ── Home / Landing Page Section ────────────────────────── */}
      {activeTab === 'home' && (
        <main className="landing-page">
          
          {/* HERO SECTION */}
          <section className="hero-section">
            <div className="badge-wrapper">
              <span className="hero-badge">Next-Generation Battery Protection</span>
            </div>
            <h1 className="hero-title">
              Edge-AI Safety Shield for Electric Vehicles
            </h1>
            <p className="hero-subtitle">
              AegisCell BMS fuses high-precision sensor signal processing with unsupervised edge machine learning. It protects lithium-ion battery packs by predicting anomalies and isolating culprit cells before faults escalate.
            </p>
            <div className="hero-actions">
              <button className="cta-btn-primary" onClick={() => setActiveTab('dashboard')}>
                Open Live Monitor
              </button>
              <a href="#architecture" className="cta-btn-secondary">
                Explore Architecture
              </a>
            </div>
          </section>

          {/* METRIC SHIELD SECTION */}
          <section className="metrics-banner">
            <div className="banner-metric">
              <span className="metric-val">10-Bit</span>
              <span className="metric-lbl">Filtering precision</span>
            </div>
            <div className="banner-divider" />
            <div className="banner-metric">
              <span className="metric-val">&lt; 0.1 ms</span>
              <span className="metric-lbl">Model Inference Latency</span>
            </div>
            <div className="banner-divider" />
            <div className="banner-metric">
              <span className="metric-val">100%</span>
              <span className="metric-lbl">Local Edge Isolation</span>
            </div>
          </section>

          {/* FEATURE PILLARS SECTION */}
          <section className="features-section">
            <h2 className="section-title">Engineered for Safe High-Performance</h2>
            <div className="features-grid">
              
              <div className="feature-card">
                <div className="feature-icon-box">📈</div>
                <h3>1D Kalman Filter Noise Rejection</h3>
                <p>
                  High-current draws and electric motors introduce severe electrical noise. Our local 1D Kalman filter filters out voltage fluctuations to ensure clean signal processing.
                </p>
              </div>

              <div className="feature-card">
                <div className="feature-icon-box">🧠</div>
                <h3>Isolation Forest AI Anomaly Detection</h3>
                <p>
                  Standard threshold rules miss slow micro-shorting. Unsupervised Isolation Forest model detects multi-dimensional cell deviation anomalies at the millivolt level.
                </p>
              </div>

              <div className="feature-card">
                <div className="feature-icon-box">🎯</div>
                <h3>Culprit Cell Isolation Diagnostics</h3>
                <p>
                  When anomalous pack behavior is detected, our model quantifies the exact contribution of each cell to point-out the culprit cell immediately for fast maintenance.
                </p>
              </div>

            </div>
          </section>

          {/* DIAGRAM FLOW / ARCHITECTURE SECTION */}
          <section id="architecture" className="arch-section">
            <h2 className="section-title">BMS Signal Processing Pipeline</h2>
            <p className="section-subtitle">
              How voltages are transformed from analog readings to active hardware cutoff decisions in real-time.
            </p>
            
            <div className="flow-container">
              <div className="flow-step-card">
                <div className="step-badge">01</div>
                <h4>Analog Sensing</h4>
                <p>ADS1115 16-Bit ADC samples individual cell voltage values sequentially.</p>
              </div>
              <div className="flow-connector">➔</div>
              <div className="flow-step-card">
                <div className="step-badge">02</div>
                <h4>Noise Filtering</h4>
                <p>Kalman filter rejects dynamic spikes and drops to smooth values.</p>
              </div>
              <div className="flow-connector">➔</div>
              <div className="flow-step-card">
                <div className="step-badge">03</div>
                <h4>AI Inference</h4>
                <p>Isolation Forest calculates multi-dimensional anomaly score &amp; culprit metrics.</p>
              </div>
              <div className="flow-connector">➔</div>
              <div className="flow-step-card">
                <div className="step-badge">04</div>
                <h4>Active Relay Cutoff</h4>
                <p>Relay trips to open the circuit immediately if safety parameters are breached.</p>
              </div>
            </div>
          </section>

          {/* DETAILED TECH SPECS TABLE SECTION */}
          <section className="specs-section">
            <h2 className="section-title">BMS Operational Specifications</h2>
            <div className="specs-table-wrapper">
              <table className="specs-table">
                <thead>
                  <tr>
                    <th>Parameter</th>
                    <th>Safety Guard Threshold</th>
                    <th>Response Action</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td><strong>Under-Voltage Protection (UVP)</strong></td>
                    <td>&lt; 2.700 Volts</td>
                    <td>Immediate Relay cutoff / Alert log</td>
                  </tr>
                  <tr>
                    <td><strong>Over-Voltage Protection (OVP)</strong></td>
                    <td>&gt; 4.220 Volts</td>
                    <td>Immediate Relay cutoff / Alert log</td>
                  </tr>
                  <tr>
                    <td><strong>Imbalance Guard (Delta Limit)</strong></td>
                    <td>&gt; 0.300 Volts difference</td>
                    <td>Relay cutoff / warning status alert</td>
                  </tr>
                  <tr>
                    <td><strong>Unsupervised Anomaly score</strong></td>
                    <td>Score &lt; −0.150</td>
                    <td>Isolation Forest trigger / safety shutdown</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>



        </main>
      )}

      {/* ── Dashboard Grid ───────────────────────────────────── */}
      {activeTab === 'dashboard' && (
        <main className="dash">

          {/* CARD 1 — 3D EV Battery Pack */}
          <div className="card">
            <div className="card-header">
              <div>
                <span className="card-title" style={{ display: 'block' }}>EV Battery Pack — Digital Twin</span>
                <span style={{ fontSize: '11px', color: 'var(--t3)', display: 'block', marginTop: '2px' }}>
                  Real-time monitored module (4 prismatic cells)
                </span>
              </div>
              <span className="card-badge">Active Pack</span>
            </div>
            <div className="card-body">
              <div className="canvas-wrap" style={{ position: 'relative' }}>
                <Battery3D voltages={voltages} />

                {/* Highly-stable offline HTML overlay for cell label text values */}
                <div className="battery-labels-overlay">
                  {voltages.map((v, i) => {
                    let labelColor = '#16a34a';
                    if (v < 2.701)      labelColor = '#dc2626';
                    else if (v < 3.0)   labelColor = '#ea580c';
                    else if (v < 3.2)   labelColor = '#d97706';

                    return (
                      <div key={i} className="cell-overlay-col">
                        <span className="cell-overlay-name">CELL {i + 1}</span>
                        <span className="cell-overlay-volts" style={{ color: labelColor }}>
                          {v.toFixed(3)}V
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* EV cell type legend */}
              <div className="ev-legend">
                <div className="ev-legend-item">
                  <span className="ev-legend-dot" style={{ background: '#16a34a' }} />
                  Healthy
                </div>
                <div className="ev-legend-item">
                  <span className="ev-legend-dot" style={{ background: '#d97706' }} />
                  Warning
                </div>
                <div className="ev-legend-item">
                  <span className="ev-legend-dot" style={{ background: '#ea580c' }} />
                  Severe Anomaly
                </div>
                <div className="ev-legend-item">
                  <span className="ev-legend-dot" style={{ background: '#dc2626' }} />
                  Isolated
                </div>
              </div>

              {/* KPIs */}
              <div className="kpi-grid">
                <div className="kpi-tile">
                  <div className="kpi-label">Avg Voltage</div>
                  <div className="kpi-val" style={{ color: '#016fb9' }}>{avgV.toFixed(3)}</div>
                  <div className="kpi-unit">Volts</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Cell Delta</div>
                  <div className="kpi-val" style={{ color: delta > 0.30 ? '#dc2626' : '#111827' }}>
                    {delta.toFixed(3)}
                  </div>
                  <div className="kpi-unit">Volts</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Pack SOH</div>
                  <div className="kpi-val" style={{ color: sohColor }}>{soh.toFixed(1)}%</div>
                  <div className="kpi-unit" style={{ color: sohColor }}>{sohTag}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Est. Temp</div>
                  <div className="kpi-val" style={{ color: Number(estTemp) > 10 ? '#d97706' : '#111827' }}>
                    {estTemp}
                  </div>
                  <div className="kpi-unit">°C</div>
                </div>
              </div>
            </div>
          </div>

          {/* CARD 2 — Live Telemetry */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">Live Cell Voltage Telemetry</span>
              <span className="card-badge">30-s Rolling</span>
            </div>
            <div className="card-body">
              <LiveCharts history={history} />
              <div className="insight">
                Kalman-filtered cell voltages streamed from Raspberry Pi edge node via WebSocket at 1 Hz.
                Anomaly detection runs the Isolation Forest model on every packet.
              </div>
            </div>
          </div>

          {/* CARD 3 — BMS Safety */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">BMS Safety Protection Layer</span>
              <div className={`status-chip ${sc}`} style={{ fontSize: '10.5px', padding: '4px 10px' }}>
                <span className="dot" />
                {relayState === 1 ? 'Pack Isolated' : 'Pack Online'}
              </div>
            </div>
            <div className="card-body">
              <div className="safety-list">
                <div className="safety-row">
                  <div className="safety-info">
                    <div className="safety-name">Under-Voltage Protection (UVP)</div>
                    <div className="safety-desc">Hard fault: any cell &lt; 2.700 V</div>
                    <div className="safety-readout">Min: {minV.toFixed(3)} V</div>
                  </div>
                  <div className={`safety-badge ${minV < 2.70 ? 'bad' : 'ok'}`}>
                    <span className="sdot" />
                    {minV < 2.70 ? 'TRIPPED' : 'SECURE'}
                  </div>
                </div>
                <div className="safety-row">
                  <div className="safety-info">
                    <div className="safety-name">Over-Voltage Protection (OVP)</div>
                    <div className="safety-desc">Hard fault: any cell &gt; 4.220 V</div>
                    <div className="safety-readout">Max: {maxV.toFixed(3)} V</div>
                  </div>
                  <div className={`safety-badge ${maxV > 4.22 ? 'bad' : 'ok'}`}>
                    <span className="sdot" />
                    {maxV > 4.22 ? 'TRIPPED' : 'SECURE'}
                  </div>
                </div>
                <div className="safety-row">
                  <div className="safety-info">
                    <div className="safety-name">Cell Imbalance Guard</div>
                    <div className="safety-desc">Soft fault: Δ &gt; 0.300 V between cells</div>
                    <div className="safety-readout">Δ: {delta.toFixed(3)} V</div>
                  </div>
                  <div className={`safety-badge ${delta > 0.30 ? 'bad' : 'ok'}`}>
                    <span className="sdot" />
                    {delta > 0.30 ? 'TRIPPED' : 'SECURE'}
                  </div>
                </div>
              </div>
              {relayState === 1 && (
                <div className="alert-bar">
                  ⚠ RELAY OPEN — {ruleTrip ? tripReason : 'AI model triggered pack isolation.'}
                </div>
              )}
            </div>
          </div>

          {/* CARD 4 — AI Diagnostics */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">AI Diagnostics &amp; Event Log</span>
              <span className="card-badge">Isolation Forest</span>
            </div>
            <div className="card-body">
              <div className="score-grid">
                <div className="score-tile">
                  <div className="score-label">Anomaly Score</div>
                  <div className="score-val"
                    style={{ color: anomalyScore < -0.05 ? '#d97706' : '#016fb9' }}>
                    {anomalyScore.toFixed(3)}
                  </div>
                  <div className="score-sub">Trip limit &lt; −0.150</div>
                </div>
                <div className="score-tile">
                  <div className="score-label">Risk Confidence</div>
                  <div className="score-val"
                    style={{ color: state !== 'NORMAL' ? '#dc2626' : '#16a34a' }}>
                    {(confidence * 100).toFixed(0)}%
                  </div>
                  <div className="score-sub">Risk probability index</div>
                </div>
              </div>

              <div className="attr-section">
                <div className="attr-section-label">Fault Attribution — Cell Deviation Breakdown</div>
                {contributions.map((c, idx) => {
                  const isCulprit = culpritCell === idx + 1;
                  const pct = Math.max(1, Math.round(c * 100));
                  return (
                    <div key={idx} className="attr-row">
                      <div className="attr-meta">
                        <span className={isCulprit ? 'culprit-name' : ''}>
                          Cell {idx + 1}{isCulprit ? ' ⚠ Culprit' : ''}
                        </span>
                        <span className={`pct${isCulprit ? ' cp' : ''}`}>{pct}%</span>
                      </div>
                      <div className="attr-track">
                        <div className={`attr-fill ${isCulprit ? 'culprit' : 'normal'}`}
                          style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="terminal">
                {logs.length === 0
                  ? <div className="terminal-empty">_ awaiting telemetry stream</div>
                  : logs.map((l, i) => (
                    <div key={i} className={`log-line ${l.state.toLowerCase()}`}>
                      <span className="ts">[{l.time}]</span>
                      <span className="msg">{l.message}</span>
                    </div>
                  ))}
              </div>
            </div>
          </div>

        </main>
      )}
    </>
  );
}
