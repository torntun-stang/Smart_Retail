import React, { useState, useEffect, useRef } from 'react';
import {
  Users,
  Leaf,
  Zap,
  Activity,
  CheckCircle2,
  AlertCircle,
  Wifi,
  WifiOff,
  Video,
  VideoOff,
  Wind,
  Thermometer,
  RotateCcw,
  Sparkles,
  Layers,
  ShieldCheck,
  Compass,
  MapPin,
  Maximize2,
  Minimize2,
  X
} from 'lucide-react';

const API_BASE_URL = 'http://localhost:8000';
const WS_URL = 'ws://localhost:8000/ws';

// Spatial metadata matching the real camera angle in Mock_cctv1
const TABLE_METADATA = {
  Table_1: {
    id: 'Table_1',
    label: 'Table 1 (Foreground)',
    location: 'Camera Foreground',
    type: 'Large A-Frame Wooden Picnic Table',
    capacity: 6,
    perspective: 'Closest to CCTV Camera (Bottom-Center)',
    tag: 'Front Row'
  },
  Table_2: {
    id: 'Table_2',
    label: 'Table 2 (Middle)',
    location: 'Mid-Ground Dining Row',
    type: 'Concrete Pedestal Table & Benches',
    capacity: 4,
    perspective: 'Center-Left Dining Corridor',
    tag: 'Main Row'
  },
  Table_3: {
    id: 'Table_3',
    label: 'Table 3 (Side Plaza)',
    location: 'Right Plaza Arcade',
    type: 'Covered Storefront Patio Table',
    capacity: 4,
    perspective: 'Under Right Building Arcade Pillars',
    tag: 'Plaza Zone'
  }
};

export default function SmartSpaceOptimizerApp() {
  const [tables, setTables] = useState({
    Table_1: 'Empty',
    Table_2: 'Empty',
    Table_3: 'Empty'
  });

  const [hvacMetrics, setHvacMetrics] = useState({
    zone_a_power_reduction_pct: 40,
    energy_status_text: 'Zone A HVAC Power: Reduced by 40% due to zero occupancy',
    hvac_fan_mode: 'Eco Low (35% Speed)',
    estimated_power_kw: 3.6,
    co2_saved_kg: 13.7,
    temperature_setpoint_c: 26.0
  });

  const [totalPersons, setTotalPersons] = useState(0);
  const [fps, setFps] = useState(0);
  const [videoInfo, setVideoInfo] = useState({ source: 'Mock_cctv1.MOV', resolution: '1080x1920' });
  const [connectionStatus, setConnectionStatus] = useState('connecting');
  const [showCameraModal, setShowCameraModal] = useState(true);
  const [isStreamFullscreen, setIsStreamFullscreen] = useState(false);
  const [isSimulationMode, setIsSimulationMode] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(new Date());

  const wsRef = useRef(null);

  // Synchronized HVAC energy calculator
  const computeEnergyMetrics = (currentTables) => {
    const occupied = Object.values(currentTables).filter((s) => s === 'Occupied').length;
    let reduction = 40;
    let text = 'Zone A HVAC Power: Reduced by 40% due to zero occupancy';
    let fan = 'Eco Low (35% Speed)';
    let kw = 3.6;
    let temp = 26.0;

    if (occupied === 1) {
      reduction = 25;
      text = 'Zone A HVAC Power: Reduced by 25% due to low occupancy (1/3 tables)';
      fan = 'Eco Moderate (55% Speed)';
      kw = 5.4;
      temp = 25.0;
    } else if (occupied === 2) {
      reduction = 15;
      text = 'Zone A HVAC Power: Reduced by 15% due to moderate occupancy (2/3 tables)';
      fan = 'Normal Mode (75% Speed)';
      kw = 7.1;
      temp = 24.0;
    } else if (occupied === 3) {
      reduction = 0;
      text = 'Zone A HVAC Power: Operating at 100% capacity due to full occupancy (3/3 tables)';
      fan = 'Max Output (95% Speed)';
      kw = 9.2;
      temp = 23.0;
    }

    return {
      zone_a_power_reduction_pct: reduction,
      energy_status_text: text,
      hvac_fan_mode: fan,
      estimated_power_kw: kw,
      co2_saved_kg: Number(((3 - occupied) * 4.2 + 1.2).toFixed(1)),
      temperature_setpoint_c: temp
    };
  };

  // WebSocket & REST Polling Connection
  useEffect(() => {
    if (isSimulationMode) {
      setConnectionStatus('simulated');
      return;
    }

    let isMounted = true;

    const connectWS = () => {
      try {
        const ws = new WebSocket(WS_URL);
        wsRef.current = ws;

        ws.onopen = () => {
          if (isMounted) setConnectionStatus('live');
        };

        ws.onmessage = (event) => {
          if (!isMounted) return;
          try {
            const data = JSON.parse(event.data);
            if (data.tables) setTables(data.tables);
            if (data.hvac_metrics) setHvacMetrics(data.hvac_metrics);
            if (data.total_persons !== undefined) setTotalPersons(data.total_persons);
            if (data.fps !== undefined) setFps(data.fps);
            if (data.video_info) setVideoInfo(data.video_info);
            setLastUpdated(new Date());
          } catch (err) {
            console.error('[WS Parse Error]:', err);
          }
        };

        ws.onerror = () => pollFallback();
        ws.onclose = () => {
          if (isMounted) {
            setConnectionStatus('polling');
            setTimeout(connectWS, 3000);
          }
        };
      } catch {
        pollFallback();
      }
    };

    const pollFallback = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/status`);
        if (res.ok) {
          const data = await res.json();
          if (data.tables) setTables(data.tables);
          if (data.hvac_metrics) setHvacMetrics(data.hvac_metrics);
          if (data.total_persons_detected !== undefined) setTotalPersons(data.total_persons_detected);
          if (data.video_info) setVideoInfo(data.video_info);
          setConnectionStatus('polling');
          setLastUpdated(new Date());
        } else {
          setConnectionStatus('disconnected');
        }
      } catch {
        setConnectionStatus('disconnected');
      }
    };

    connectWS();
    const interval = setInterval(() => {
      if (wsRef.current?.readyState !== WebSocket.OPEN) {
        pollFallback();
      }
    }, 1500);

    return () => {
      isMounted = false;
      clearInterval(interval);
      if (wsRef.current) wsRef.current.close();
    };
  }, [isSimulationMode]);

  const toggleTable = (key) => {
    setTables((prev) => {
      const next = { ...prev, [key]: prev[key] === 'Occupied' ? 'Empty' : 'Occupied' };
      setHvacMetrics(computeEnergyMetrics(next));
      return next;
    });
    setLastUpdated(new Date());
  };

  const occupiedCount = ['Table_1', 'Table_2', 'Table_3'].filter((k) => tables[k] === 'Occupied').length;
  const emptyCount = 3 - occupiedCount;
  const occupancyRate = Math.round((occupiedCount / 3) * 100);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col antialiased">
      {/* ================= HEADER BAR ================= */}
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur-md sticky top-0 z-40 px-6 py-4">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-gradient-to-tr from-emerald-500 to-cyan-500 text-slate-950 shadow-lg shadow-emerald-500/20">
              <Zap className="w-6 h-6 stroke-[2.5]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl font-bold tracking-tight text-white">Smart Space &amp; Energy Optimizer</h1>
                <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-400 border border-emerald-500/30">
                  CCTV PoC
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Live Video: <code className="text-cyan-400 font-mono">{videoInfo.source}</code> ({videoInfo.resolution || '1080x1920'}) • AI CCTV Table Occupancy &amp; Dynamic HVAC
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => setShowCameraModal(!showCameraModal)}
              className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
            >
              {showCameraModal ? <VideoOff className="w-4 h-4 text-rose-400" /> : <Video className="w-4 h-4 text-cyan-400" />}
              {showCameraModal ? 'Hide Camera Stream' : 'View Camera Stream'}
            </button>

            <button
              onClick={() => setIsSimulationMode(!isSimulationMode)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
                isSimulationMode
                  ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                  : 'bg-slate-800 text-slate-300 border-slate-700 hover:bg-slate-700'
              }`}
            >
              <RotateCcw className="w-3.5 h-3.5" />
              {isSimulationMode ? 'Manual Sim ON' : 'Live Video Mode'}
            </button>

            <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-semibold bg-slate-900 border border-slate-800">
              {connectionStatus === 'live' && (
                <>
                  <span className="relative flex h-2 w-2">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                    <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
                  </span>
                  <Wifi className="w-3.5 h-3.5 text-emerald-400" />
                  <span className="text-emerald-400">Live AI Feed</span>
                </>
              )}
              {connectionStatus === 'polling' && (
                <>
                  <span className="h-2 w-2 rounded-full bg-cyan-400 animate-pulse"></span>
                  <Activity className="w-3.5 h-3.5 text-cyan-400" />
                  <span className="text-cyan-400">REST Stream (1.5s)</span>
                </>
              )}
              {connectionStatus === 'simulated' && (
                <>
                  <span className="h-2 w-2 rounded-full bg-amber-400"></span>
                  <span className="text-amber-400">Manual Testing</span>
                </>
              )}
              {connectionStatus === 'disconnected' && (
                <>
                  <span className="h-2 w-2 rounded-full bg-rose-500"></span>
                  <WifiOff className="w-3.5 h-3.5 text-rose-400" />
                  <span className="text-rose-400">Backend Offline</span>
                </>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* ================= MAIN DASHBOARD BODY ================= */}
      <main className="flex-1 max-w-7xl mx-auto w-full p-4 sm:p-6 space-y-6">
        {/* TOP KPI STRIP */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="bg-slate-900/60 border border-slate-800/80 rounded-2xl p-4">
            <div className="flex items-center justify-between text-slate-400 mb-1">
              <span className="text-xs font-medium uppercase tracking-wider">Empty Tables</span>
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
            </div>
            <div className="text-3xl font-bold text-emerald-400">{emptyCount} / 3</div>
            <p className="text-[11px] text-slate-400 mt-1">Available for diners</p>
          </div>

          <div className="bg-slate-900/60 border border-slate-800/80 rounded-2xl p-4">
            <div className="flex items-center justify-between text-slate-400 mb-1">
              <span className="text-xs font-medium uppercase tracking-wider">Occupied Tables</span>
              <Users className="w-4 h-4 text-rose-400" />
            </div>
            <div className="text-3xl font-bold text-rose-400">{occupiedCount} / 3</div>
            <p className="text-[11px] text-slate-400 mt-1">{occupancyRate}% cafeteria utilization</p>
          </div>

          <div className="bg-slate-900/60 border border-slate-800/80 rounded-2xl p-4">
            <div className="flex items-center justify-between text-slate-400 mb-1">
              <span className="text-xs font-medium uppercase tracking-wider">HVAC Power Cut</span>
              <Leaf className="w-4 h-4 text-teal-400" />
            </div>
            <div className="text-3xl font-bold text-teal-400">-{hvacMetrics.zone_a_power_reduction_pct}%</div>
            <p className="text-[11px] text-slate-400 mt-1">Active cooling curtailment</p>
          </div>

          <div className="bg-slate-900/60 border border-slate-800/80 rounded-2xl p-4">
            <div className="flex items-center justify-between text-slate-400 mb-1">
              <span className="text-xs font-medium uppercase tracking-wider">Persons Detected</span>
              <ShieldCheck className="w-4 h-4 text-cyan-400" />
            </div>
            <div className="text-3xl font-bold text-cyan-400">{totalPersons}</div>
            <p className="text-[11px] text-slate-400 mt-1">YOLOv8 AI Class 0</p>
          </div>
        </div>

        {/* LIVE CCTV STREAM MODAL / COLLAPSIBLE ACCORDION */}
        {showCameraModal && (
          <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-2xl p-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-3">
              <div className="flex items-center gap-2">
                <Video className="w-5 h-5 text-cyan-400" />
                <h3 className="font-semibold text-sm text-slate-200">
                  Live CCTV Video Stream with Calibrated Table ROIs ({videoInfo.source})
                </h3>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setIsStreamFullscreen(true)}
                  className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition"
                  title="Expand to Fullscreen / Focus View"
                >
                  <Maximize2 className="w-3.5 h-3.5 text-cyan-400" />
                  <span className="hidden sm:inline">Enlarge</span>
                </button>
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-cyan-500/20 text-cyan-400 border border-cyan-500/30 font-mono">
                  {API_BASE_URL}/video_feed
                </span>
              </div>
            </div>

            {/* Centered & Enlarged CCTV Stream Container: Full centering, responsive 85vh scaling, no left-bias */}
            <div
              className="relative w-full bg-slate-950 rounded-xl overflow-hidden p-3 border border-slate-800 shadow-inner flex items-center justify-center"
              style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '65vh' }}
            >
              <img
                src={`${API_BASE_URL}/video_feed`}
                alt="Live AI CCTV Feed with Table ROIs"
                className="rounded-xl border border-slate-800 shadow-2xl block mx-auto"
                style={{ maxHeight: '85vh', width: 'auto', objectFit: 'contain' }}
                onError={(e) => {
                  e.target.style.display = 'none';
                  e.target.nextSibling.style.display = 'flex';
                }}
              />
              <div
                style={{ display: 'none' }}
                className="absolute inset-0 flex-col items-center justify-center bg-slate-950 p-6 text-center"
              >
                <AlertCircle className="w-10 h-10 text-amber-400 mb-2" />
                <p className="text-sm font-semibold text-slate-300">CCTV Stream Offline</p>
                <p className="text-xs text-slate-500 max-w-sm mt-1">
                  Ensure the FastAPI backend is running via <code className="text-cyan-400">python main.py</code> in the backend folder.
                </p>
              </div>
            </div>
            <p className="text-[11px] text-slate-400 mt-2 text-center">
              Green Box = Empty Table ROI • Yellow Box = Confirming Dwell • Red Box = Occupied Table ROI • Yellow Circles = Person Centers
            </p>
          </div>
        )}

        {/* FULLSCREEN FOCUSED CCTV MODAL */}
        {isStreamFullscreen && (
          <div
            className="fixed inset-0 z-50 bg-slate-950/95 backdrop-blur-md p-4 sm:p-6 flex flex-col justify-center items-center"
            style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh' }}
          >
            <div className="flex justify-between items-center w-full max-w-5xl mb-3 px-2">
              <div className="flex items-center gap-2">
                <Video className="w-5 h-5 text-cyan-400" />
                <span className="font-bold text-sm text-slate-100">
                  CCTV Live View • {videoInfo.source}
                </span>
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 font-mono">
                  9:16 Portrait Preserved
                </span>
              </div>
              <button
                onClick={() => setIsStreamFullscreen(false)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
              >
                <Minimize2 className="w-4 h-4 text-rose-400" />
                <span>Close Fullscreen</span>
              </button>
            </div>

            <div
              className="w-full flex-1 flex justify-center items-center"
              style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '85vh' }}
            >
              <img
                src={`${API_BASE_URL}/video_feed`}
                alt="Fullscreen Live AI CCTV Stream"
                className="rounded-2xl border border-slate-800 shadow-2xl block mx-auto"
                style={{ maxHeight: '85vh', width: 'auto', objectFit: 'contain' }}
              />
            </div>
          </div>
        )}

        {/* ================= 2D FLOOR PLAN & HVAC METRICS ================= */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* ================= 2D FLOOR PLAN (2 COLS) ================= */}
          <div className="lg:col-span-2 bg-slate-900/60 border border-slate-800/80 rounded-2xl p-5 flex flex-col">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 border-b border-slate-800 gap-2">
              <div className="flex items-center gap-2.5">
                <Layers className="w-5 h-5 text-emerald-400" />
                <div>
                  <h2 className="font-bold text-slate-100 text-base">2D Cafeteria Floor Plan (CCTV Perspective)</h2>
                  <p className="text-xs text-slate-400">
                    Spatially mapped to <code className="text-cyan-300">Mock_cctv1</code> camera geometry: Foreground, Middle, and Side Table
                  </p>
                </div>
              </div>

              {/* Status Legend */}
              <div className="flex items-center gap-4 text-xs font-medium">
                <div className="flex items-center gap-1.5">
                  <span className="w-3 h-3 rounded-md bg-emerald-500/20 border border-emerald-500 shadow-sm shadow-emerald-500/30"></span>
                  <span className="text-slate-300">Green = Empty</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="w-3 h-3 rounded-md bg-rose-500/20 border border-rose-500 shadow-sm shadow-rose-500/30"></span>
                  <span className="text-slate-300">Red = Occupied</span>
                </div>
              </div>
            </div>

            {/* Architectural 2D Floor Plan Canvas mirroring camera view */}
            <div className="relative mt-5 flex-1 min-h-[460px] bg-slate-950/80 border border-slate-800 rounded-xl p-5 flex flex-col justify-between overflow-hidden">
              {/* Floor grid pattern */}
              <div
                className="absolute inset-0 opacity-20 pointer-events-none"
                style={{
                  backgroundImage:
                    'radial-gradient(circle at 1px 1px, #64748b 1px, transparent 0)',
                  backgroundSize: '24px 24px'
                }}
              />

              {/* Top Orientation Banner */}
              <div className="flex justify-between items-center text-[11px] font-mono text-slate-400 relative z-10 border-b border-slate-800/60 pb-2">
                <span className="flex items-center gap-1">
                  <Compass className="w-3.5 h-3.5 text-slate-400" /> [NORTH] STORE ARCADE &amp; PILLARS
                </span>
                <span className="text-cyan-400">FOV: 1080x1920 PORTRAIT PERSPECTIVE</span>
                <span>[EAST] PLAZA COURTYARD</span>
              </div>

              {/* Spatially arranged layout mirroring Mock_cctv1 */}
              <div className="relative z-10 my-4 flex-1 flex flex-col justify-between gap-5">
                {/* Upper Level: Middle Table (Left) + Walking Corridor + Side Table (Right Plaza) */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-6 items-stretch">
                  {/* Table 2: Middle Table (Center-Left dining row) */}
                  {(() => {
                    const isOccupied = (tables.Table_2 || 'Empty') === 'Occupied';
                    const meta = TABLE_METADATA.Table_2;
                    return (
                      <div
                        onClick={() => isSimulationMode && toggleTable('Table_2')}
                        className={`p-4 rounded-xl border-2 transition-all flex flex-col justify-between ${
                          isSimulationMode ? 'cursor-pointer hover:scale-[1.02]' : ''
                        } ${
                          isOccupied
                            ? 'bg-rose-950/30 border-rose-500 text-rose-100 shadow-lg shadow-rose-900/20'
                            : 'bg-emerald-950/30 border-emerald-500 text-emerald-100 shadow-lg shadow-emerald-900/20'
                        }`}
                      >
                        <div className="flex justify-between items-center mb-2">
                          <span className="text-xs font-mono font-bold text-slate-200">{meta.label}</span>
                          <span
                            className={`text-[10px] font-extrabold uppercase px-2 py-0.5 rounded-full border ${
                              isOccupied
                                ? 'bg-rose-500/20 text-rose-400 border-rose-500/40 animate-pulse'
                                : 'bg-emerald-500/20 text-emerald-400 border-emerald-500/40'
                            }`}
                          >
                            {tables.Table_2 || 'Empty'}
                          </span>
                        </div>

                        {/* Visual Table Blueprint */}
                        <div className="my-3 py-3 flex flex-col items-center justify-center">
                          <div className="flex gap-3 mb-1">
                            <span className={`w-3.5 h-1.5 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                            <span className={`w-3.5 h-1.5 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                          </div>
                          <div
                            className={`w-28 h-16 rounded-lg border-2 flex flex-col items-center justify-center transition-colors ${
                              isOccupied
                                ? 'bg-rose-900/40 border-rose-500 text-rose-300'
                                : 'bg-emerald-900/40 border-emerald-500 text-emerald-300'
                            }`}
                          >
                            <Users className="w-4 h-4 mb-0.5" />
                            <span className="text-[10px] font-semibold">{meta.capacity} Seats</span>
                          </div>
                          <div className="flex gap-3 mt-1">
                            <span className={`w-3.5 h-1.5 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                            <span className={`w-3.5 h-1.5 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                          </div>
                        </div>

                        <div className="pt-2 border-t border-slate-800/80 text-[10px] text-slate-400">
                          <div className="font-medium text-slate-200">{meta.location}</div>
                          <div className="text-slate-500">{meta.type}</div>
                        </div>
                      </div>
                    );
                  })()}

                  {/* Table 3: Side Table (Right Plaza under storefront arcade) */}
                  {(() => {
                    const isOccupied = (tables.Table_3 || 'Empty') === 'Occupied';
                    const meta = TABLE_METADATA.Table_3;
                    return (
                      <div
                        onClick={() => isSimulationMode && toggleTable('Table_3')}
                        className={`p-4 rounded-xl border-2 transition-all flex flex-col justify-between ${
                          isSimulationMode ? 'cursor-pointer hover:scale-[1.02]' : ''
                        } ${
                          isOccupied
                            ? 'bg-rose-950/30 border-rose-500 text-rose-100 shadow-lg shadow-rose-900/20'
                            : 'bg-emerald-950/30 border-emerald-500 text-emerald-100 shadow-lg shadow-emerald-900/20'
                        }`}
                      >
                        <div className="flex justify-between items-center mb-2">
                          <span className="text-xs font-mono font-bold text-slate-200">{meta.label}</span>
                          <span
                            className={`text-[10px] font-extrabold uppercase px-2 py-0.5 rounded-full border ${
                              isOccupied
                                ? 'bg-rose-500/20 text-rose-400 border-rose-500/40 animate-pulse'
                                : 'bg-emerald-500/20 text-emerald-400 border-emerald-500/40'
                            }`}
                          >
                            {tables.Table_3 || 'Empty'}
                          </span>
                        </div>

                        {/* Visual Table Blueprint */}
                        <div className="my-3 py-3 flex flex-col items-center justify-center">
                          <div className="flex gap-3 mb-1">
                            <span className={`w-3.5 h-1.5 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                            <span className={`w-3.5 h-1.5 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                          </div>
                          <div
                            className={`w-28 h-16 rounded-lg border-2 flex flex-col items-center justify-center transition-colors ${
                              isOccupied
                                ? 'bg-rose-900/40 border-rose-500 text-rose-300'
                                : 'bg-emerald-900/40 border-emerald-500 text-emerald-300'
                            }`}
                          >
                            <Users className="w-4 h-4 mb-0.5" />
                            <span className="text-[10px] font-semibold">{meta.capacity} Seats</span>
                          </div>
                          <div className="flex gap-3 mt-1">
                            <span className={`w-3.5 h-1.5 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                            <span className={`w-3.5 h-1.5 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                          </div>
                        </div>

                        <div className="pt-2 border-t border-slate-800/80 text-[10px] text-slate-400">
                          <div className="font-medium text-slate-200">{meta.location}</div>
                          <div className="text-slate-500">{meta.type}</div>
                        </div>
                      </div>
                    );
                  })()}
                </div>

                {/* Walkway Pathway Indicator */}
                <div className="flex items-center justify-center py-1">
                  <div className="w-full border-t border-dashed border-slate-800 flex items-center justify-center">
                    <span className="bg-slate-950 px-3 text-[10px] font-mono text-slate-500">
                      ◄ Paved Pedestrian Walkway ►
                    </span>
                  </div>
                </div>

                {/* Lower Level: Foreground Table (Table 1) Spanning Front Perspective */}
                {(() => {
                  const isOccupied = (tables.Table_1 || 'Empty') === 'Occupied';
                  const meta = TABLE_METADATA.Table_1;
                  return (
                    <div
                      onClick={() => isSimulationMode && toggleTable('Table_1')}
                      className={`p-4 rounded-xl border-2 transition-all flex flex-col justify-between ${
                        isSimulationMode ? 'cursor-pointer hover:scale-[1.01]' : ''
                      } ${
                        isOccupied
                          ? 'bg-rose-950/30 border-rose-500 text-rose-100 shadow-xl shadow-rose-900/20'
                          : 'bg-emerald-950/30 border-emerald-500 text-emerald-100 shadow-xl shadow-emerald-900/20'
                      }`}
                    >
                      <div className="flex justify-between items-center mb-2">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-mono font-bold text-slate-200">{meta.label}</span>
                          <span className="text-[10px] px-2 py-0.5 rounded bg-slate-800 text-cyan-300 font-semibold">
                            Primary Camera Focus
                          </span>
                        </div>
                        <span
                          className={`text-[10px] font-extrabold uppercase px-2.5 py-0.5 rounded-full border ${
                            isOccupied
                              ? 'bg-rose-500/20 text-rose-400 border-rose-500/40 animate-pulse'
                              : 'bg-emerald-500/20 text-emerald-400 border-emerald-500/40'
                          }`}
                        >
                          {tables.Table_1 || 'Empty'}
                        </span>
                      </div>

                      {/* Visual Table Blueprint for Foreground Table */}
                      <div className="my-2 py-2 flex items-center justify-center gap-6">
                        <div className="flex flex-col gap-2">
                          <span className={`w-2 h-6 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                          <span className={`w-2 h-6 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                        </div>
                        <div
                          className={`w-52 h-16 rounded-lg border-2 flex flex-col items-center justify-center transition-colors ${
                            isOccupied
                              ? 'bg-rose-900/40 border-rose-500 text-rose-300'
                              : 'bg-emerald-900/40 border-emerald-500 text-emerald-300'
                          }`}
                        >
                          <Users className="w-5 h-5 mb-0.5" />
                          <span className="text-xs font-semibold">{meta.capacity} Seats (A-Frame Bench)</span>
                        </div>
                        <div className="flex flex-col gap-2">
                          <span className={`w-2 h-6 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                          <span className={`w-2 h-6 rounded-full ${isOccupied ? 'bg-rose-500/60' : 'bg-emerald-500/60'}`} />
                        </div>
                      </div>

                      <div className="pt-2 border-t border-slate-800/80 text-[10px] text-slate-400 flex justify-between items-center">
                        <span className="font-medium text-slate-200">{meta.location} — {meta.type}</span>
                        <span className="text-slate-500 font-mono">ROI: [320, 1120, 1080, 1900]</span>
                      </div>
                    </div>
                  );
                })()}
              </div>

              {/* Bottom Orientation Banner */}
              <div className="flex justify-between items-center text-[11px] font-mono text-slate-400 relative z-10 border-t border-slate-800/60 pt-2">
                <span className="flex items-center gap-1.5">
                  <MapPin className="w-3.5 h-3.5 text-emerald-400" /> [SOUTH] CCTV CAMERA 01 MOUNT POSITION
                </span>
                <span>Last updated: {lastUpdated.toLocaleTimeString()}</span>
              </div>
            </div>
          </div>

          {/* ================= ENERGY SAVING WIDGET (1 COL) ================= */}
          <div className="bg-slate-900/60 border border-slate-800/80 rounded-2xl p-5 flex flex-col justify-between">
            <div>
              <div className="flex items-center gap-2.5 pb-4 border-b border-slate-800">
                <div className="p-2 rounded-xl bg-teal-500/10 text-teal-400 border border-teal-500/20">
                  <Leaf className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="font-bold text-slate-100 text-base">Energy Saving Status</h2>
                  <p className="text-xs text-slate-400">Synchronized HVAC Micro-Zoning</p>
                </div>
              </div>

              {/* Callout Banner */}
              <div className="mt-5 p-4 rounded-xl bg-gradient-to-br from-teal-950/40 to-emerald-950/30 border border-teal-500/30">
                <div className="flex items-center gap-2 text-teal-400 text-xs font-semibold uppercase tracking-wider mb-1">
                  <Sparkles className="w-3.5 h-3.5" />
                  <span>Real-Time Optimization</span>
                </div>
                <h3 className="text-base font-bold text-white leading-snug">
                  {hvacMetrics.energy_status_text}
                </h3>
                <p className="text-xs text-slate-400 mt-1">
                  Chiller and variable-speed fan throttled based on table density detected in <code className="text-cyan-400">{videoInfo.source}</code>.
                </p>
              </div>

              {/* Live Metric Meters */}
              <div className="mt-5 space-y-3">
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <div className="flex justify-between items-center text-xs mb-1.5">
                    <span className="text-slate-400">HVAC Power Curtailment</span>
                    <span className="font-bold text-teal-400">-{hvacMetrics.zone_a_power_reduction_pct}%</span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-teal-500 to-emerald-400 transition-all duration-500 rounded-full"
                      style={{ width: `${Math.max(10, hvacMetrics.zone_a_power_reduction_pct)}%` }}
                    />
                  </div>
                </div>

                <div className="flex items-center justify-between p-3 rounded-xl bg-slate-950 border border-slate-800 text-xs">
                  <span className="flex items-center gap-2 text-slate-300">
                    <Zap className="w-4 h-4 text-amber-400" />
                    <span>Current Power Load</span>
                  </span>
                  <span className="font-mono font-bold text-slate-100">
                    {hvacMetrics.estimated_power_kw} kW{' '}
                    <span className="text-[10px] text-slate-500 font-normal">(Base: 9.2 kW)</span>
                  </span>
                </div>

                <div className="flex items-center justify-between p-3 rounded-xl bg-slate-950 border border-slate-800 text-xs">
                  <span className="flex items-center gap-2 text-slate-300">
                    <Wind className="w-4 h-4 text-cyan-400" />
                    <span>VAV Fan Operation</span>
                  </span>
                  <span className="font-semibold text-cyan-300">{hvacMetrics.hvac_fan_mode}</span>
                </div>

                <div className="flex items-center justify-between p-3 rounded-xl bg-slate-950 border border-slate-800 text-xs">
                  <span className="flex items-center gap-2 text-slate-300">
                    <Leaf className="w-4 h-4 text-emerald-400" />
                    <span>CO₂ Emission Offset</span>
                  </span>
                  <span className="font-bold text-emerald-400">~{hvacMetrics.co2_saved_kg} kg CO₂ / day</span>
                </div>

                <div className="flex items-center justify-between p-3 rounded-xl bg-slate-950 border border-slate-800 text-xs">
                  <span className="flex items-center gap-2 text-slate-300">
                    <Thermometer className="w-4 h-4 text-rose-400" />
                    <span>Adaptive Setpoint</span>
                  </span>
                  <span className="font-bold text-slate-100">{hvacMetrics.temperature_setpoint_c} °C</span>
                </div>
              </div>
            </div>

            <div className="mt-5 p-3 rounded-xl bg-emerald-950/20 border border-emerald-800/30 text-[11px] text-emerald-300/90 leading-relaxed">
              <strong>Sustainability Impact:</strong> Modulating zone airflow when tables are empty eliminates overcooling and reduces commercial building energy consumption by up to 40%.
            </div>
          </div>
        </div>

        {/* LIVE JSON ENDPOINT PAYLOAD */}
        <div className="bg-slate-900/60 border border-slate-800/80 rounded-2xl p-4">
          <div className="flex items-center justify-between pb-2 mb-2 border-b border-slate-800 text-xs text-slate-400">
            <span className="font-mono">LIVE API ENDPOINT: GET /api/tables</span>
            <span className="text-[11px] text-slate-500 font-mono">Real-Time JSON Output</span>
          </div>
          <pre className="font-mono text-xs text-emerald-400 bg-slate-950 p-3 rounded-lg overflow-x-auto">
            {JSON.stringify(tables, null, 2)}
          </pre>
        </div>
      </main>

      {/* FOOTER */}
      <footer className="border-t border-slate-800/80 bg-slate-900/40 py-4 px-6 text-center text-xs text-slate-500">
        Smart Space &amp; Energy Optimizer • Calibrated for Mock_cctv1 • YOLOv8 AI CCTV + FastAPI + React Tailwind
      </footer>
    </div>
  );
}