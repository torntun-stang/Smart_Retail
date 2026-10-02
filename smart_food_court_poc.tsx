import React, { useState, useEffect, useRef } from 'react';
import { 
  MonitorPlay, 
  SquareSquare, 
  Activity, 
  Leaf, 
  Users, 
  Cctv,
  Zap,
  PowerOff,
  AlertCircle
} from 'lucide-react';

// Initial floor plan setup - 12 tables arranged in a food court grid
const INITIAL_TABLES = Array.from({ length: 12 }, (_, i) => {
  // Creating a 4x3 grid layout using percentages
  const col = i % 4;
  const row = Math.floor(i / 4);
  return {
    id: i + 1,
    name: `Table ${String.fromCharCode(65 + row)}${col + 1}`, // A1, A2, B1, etc.
    occupied: false,
    x: 10 + col * 22, // X position in %
    y: 15 + row * 28, // Y position in %
    width: 14, // Width in %
    height: 18, // Height in %
    confidence: 0,
    zone: col < 2 ? 'Zone A (East)' : 'Zone B (West)'
  };
});

export default function SmartFoodCourtApp() {
  const [tables, setTables] = useState(INITIAL_TABLES);
  const [isSimulating, setIsSimulating] = useState(false);
  const [showAiOverlay, setShowAiOverlay] = useState(false);
  const [logs, setLogs] = useState([
    { id: 'init', time: new Date().toLocaleTimeString(), msg: 'System initialized. Awaiting CCTV stream...', type: 'info' }
  ]);

  const logsEndRef = useRef(null);

  // Auto-scroll logs
  useEffect(() => {
    if (logsEndRef.current) {
      logsEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [logs]);

  useEffect(() => {
    let intervalId;

    if (isSimulating) {
      intervalId = setInterval(() => {
        setTables(prevTables => {
          const newTables = [...prevTables];
          // Randomly pick 1 or 2 tables to change state
          const numChanges = Math.floor(Math.random() * 2) + 1;
          
          for (let i = 0; i < numChanges; i++) {
            const randomIndex = Math.floor(Math.random() * newTables.length);
            const table = newTables[randomIndex];
            const willBeOccupied = !table.occupied;
            
            // Generate simulated AI confidence (85% to 99%)
            const confidence = willBeOccupied ? (85 + Math.random() * 14).toFixed(1) : 0;
            
            newTables[randomIndex] = {
              ...table,
              occupied: willBeOccupied,
              confidence: confidence
            };

            // Add log entry
            setLogs(prev => {
              const newLog = {
                id: Date.now() + i,
                time: new Date().toLocaleTimeString(),
                msg: willBeOccupied 
                  ? `Person detected at ${table.name} (${confidence}% confidence).` 
                  : `Table ${table.name} is now empty.`,
                type: willBeOccupied ? 'detect' : 'empty'
              };
              return [...prev, newLog].slice(-20); // Keep last 20 logs
            });
          }
          return newTables;
        });
      }, 2500); // Trigger event every 2.5 seconds
    }

    return () => {
      if (intervalId) clearInterval(intervalId);
    };
  }, [isSimulating]);

  const occupiedCount = tables.filter(t => t.occupied).length;
  const totalTables = tables.length;
  const occupancyRate = (occupiedCount / totalTables) * 100;

  // Energy Status Logic based on Sustainability Pitch
  let energyStatus = {
    label: "Normal Operation",
    color: "text-green-500",
    bg: "bg-green-500/10",
    icon: <Zap className="w-5 h-5 text-green-500" />,
    action: "HVAC & Lighting at 100%"
  };

  if (occupancyRate === 0) {
    energyStatus = {
      label: "Power Saving Mode",
      color: "text-blue-400",
      bg: "bg-blue-400/10",
      icon: <PowerOff className="w-5 h-5 text-blue-400" />,
      action: "HVAC on standby, Lighting dimmed 70%"
    };
  } else if (occupancyRate < 40) {
    energyStatus = {
      label: "Zone Optimization",
      color: "text-amber-500",
      bg: "bg-amber-500/10",
      icon: <Leaf className="w-5 h-5 text-amber-500" />,
      action: "Dimming lights in empty zones (-30% HVAC)"
    };
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-200 font-sans p-4 md:p-6 lg:p-8">
      {/* Header */}
      <header className="flex flex-col md:flex-row justify-between items-start md:items-center mb-8 gap-4 border-b border-slate-800 pb-6">
        <div>
          <h1 className="text-2xl md:text-3xl font-bold text-white flex items-center gap-3">
            <Cctv className="w-8 h-8 text-blue-500" />
            Smart Space & Energy Optimizer
          </h1>
          <p className="text-slate-400 mt-1">PoC Dashboard for The Mall Hackathon</p>
        </div>
        
        <div className="flex gap-3">
          <button 
            onClick={() => setShowAiOverlay(!showAiOverlay)}
            className={`px-4 py-2 rounded-lg font-medium flex items-center gap-2 transition-all ${
              showAiOverlay ? 'bg-indigo-600 text-white' : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
            }`}
          >
            <SquareSquare className="w-4 h-4" />
            AI Vision Overlay
          </button>
          <button 
            onClick={() => setIsSimulating(!isSimulating)}
            className={`px-4 py-2 rounded-lg font-medium flex items-center gap-2 transition-all ${
              isSimulating ? 'bg-red-500/20 text-red-400 border border-red-500/50' : 'bg-blue-600 text-white hover:bg-blue-500'
            }`}
          >
            <MonitorPlay className="w-4 h-4" />
            {isSimulating ? 'Stop Simulation' : 'Start Simulation'}
          </button>
        </div>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 lg:gap-8">
        
        {/* Left Column: Floor Plan */}
        <div className="lg:col-span-2 space-y-6">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl relative overflow-hidden">
            <div className="flex justify-between items-center mb-6">
              <h2 className="text-xl font-semibold text-white flex items-center gap-2">
                <Activity className="w-5 h-5 text-blue-400" />
                Live Floor Plan View
              </h2>
              <div className="flex gap-4 text-sm font-medium">
                <div className="flex items-center gap-2">
                  <div className="w-3 h-3 rounded-full bg-emerald-500 shadow-[0_0_10px_rgba(16,185,129,0.5)]"></div>
                  <span className="text-slate-300">Available</span>
                </div>
                <div className="flex items-center gap-2">
                  <div className="w-3 h-3 rounded-full bg-rose-500 shadow-[0_0_10px_rgba(244,63,94,0.5)]"></div>
                  <span className="text-slate-300">Occupied</span>
                </div>
              </div>
            </div>

            {/* Floor Plan Container */}
            <div className="relative w-full aspect-video bg-slate-950 border border-slate-800 rounded-xl overflow-hidden bg-[radial-gradient(#1e293b_1px,transparent_1px)] [background-size:20px_20px]">
              
              {/* Zone Dividers */}
              <div className="absolute top-0 bottom-0 left-1/2 w-px bg-slate-800/50 border-r border-dashed border-slate-700/50"></div>
              <div className="absolute top-2 left-4 text-xs font-bold text-slate-600 uppercase tracking-widest">Zone A (East)</div>
              <div className="absolute top-2 right-4 text-xs font-bold text-slate-600 uppercase tracking-widest">Zone B (West)</div>

              {/* Tables */}
              {tables.map(table => (
                <div 
                  key={table.id}
                  className={`absolute rounded-lg border-2 transition-all duration-500 flex flex-col items-center justify-center ${
                    table.occupied 
                      ? 'bg-rose-500/20 border-rose-500 shadow-[0_0_15px_rgba(244,63,94,0.3)]' 
                      : 'bg-emerald-500/10 border-emerald-500/50 hover:bg-emerald-500/20 hover:border-emerald-500'
                  }`}
                  style={{
                    left: `${table.x}%`,
                    top: `${table.y}%`,
                    width: `${table.width}%`,
                    height: `${table.height}%`
                  }}
                >
                  <span className={`text-sm font-bold ${table.occupied ? 'text-rose-400' : 'text-emerald-400'}`}>
                    {table.name}
                  </span>
                  
                  {/* AI Vision Overlay (Bounding Box Simulation) */}
                  {showAiOverlay && table.occupied && (
                    <div className="absolute -inset-2 border-2 border-dashed border-cyan-400 rounded animate-pulse pointer-events-none">
                      <div className="absolute -top-6 left-0 bg-cyan-900/80 text-cyan-300 text-[10px] px-1.5 py-0.5 rounded border border-cyan-700 font-mono whitespace-nowrap">
                        Person {table.confidence}%
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
            
            {/* Context Note */}
            <div className="mt-4 flex items-start gap-3 bg-blue-500/10 border border-blue-500/20 p-4 rounded-xl text-sm text-blue-200">
              <AlertCircle className="w-5 h-5 text-blue-400 shrink-0 mt-0.5" />
              <p>
                <strong>ESG Governance Note:</strong> This system uses edge-computing Object Detection. Camera streams are converted to coordinate data instantly. No images or personal data (PDPA) are recorded or stored in the database.
              </p>
            </div>
          </div>
        </div>

        {/* Right Column: Dashboard & Logs */}
        <div className="space-y-6">
          
          {/* Stats Grid */}
          <div className="grid grid-cols-2 gap-4">
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg">
              <div className="flex items-center gap-2 text-slate-400 mb-2">
                <Users className="w-4 h-4" />
                <h3 className="text-sm font-medium">Available Tables</h3>
              </div>
              <p className="text-4xl font-bold text-white">{totalTables - occupiedCount}</p>
              <p className="text-xs text-slate-500 mt-1">out of {totalTables} total</p>
            </div>
            
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg">
              <div className="flex items-center gap-2 text-slate-400 mb-2">
                <Activity className="w-4 h-4" />
                <h3 className="text-sm font-medium">Occupancy</h3>
              </div>
              <p className="text-4xl font-bold text-white">{Math.round(occupancyRate)}%</p>
              
              {/* Progress Bar */}
              <div className="w-full bg-slate-800 rounded-full h-1.5 mt-3">
                <div 
                  className={`h-1.5 rounded-full transition-all duration-1000 ${occupancyRate > 75 ? 'bg-rose-500' : occupancyRate > 40 ? 'bg-amber-500' : 'bg-emerald-500'}`}
                  style={{ width: `${occupancyRate}%` }}
                ></div>
              </div>
            </div>
          </div>

          {/* Energy Status Card - The Sustainability Pitch */}
          <div className={`bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-lg relative overflow-hidden`}>
            {/* Decorative background glow */}
            <div className={`absolute top-0 right-0 w-32 h-32 rounded-full blur-3xl opacity-20 -mr-10 -mt-10 ${energyStatus.bg.split('/')[0]}`}></div>
            
            <h3 className="text-sm font-medium text-slate-400 mb-4 uppercase tracking-wider">Sustainability Impact</h3>
            
            <div className="flex items-center gap-4 mb-3">
              <div className={`p-3 rounded-xl ${energyStatus.bg}`}>
                {energyStatus.icon}
              </div>
              <div>
                <p className={`text-lg font-bold ${energyStatus.color}`}>{energyStatus.label}</p>
                <p className="text-sm text-slate-300">{energyStatus.action}</p>
              </div>
            </div>
            
            {occupancyRate < 50 && (
              <div className="mt-4 pt-4 border-t border-slate-800/50">
                <p className="text-xs text-slate-400">
                  <span className="text-emerald-400 font-bold">Estimated Savings:</span> System is routing 40% less cooling to Zone B due to low occupancy.
                </p>
              </div>
            )}
          </div>

          {/* Live AI Logs */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-lg flex flex-col h-[320px]">
            <div className="p-5 border-b border-slate-800 flex justify-between items-center bg-slate-900/50 rounded-t-2xl">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <MonitorPlay className="w-4 h-4 text-indigo-400" />
                Live AI Event Logs
              </h3>
              {isSimulating && (
                <span className="flex h-2 w-2 relative">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-rose-400 opacity-75"></span>
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-rose-500"></span>
                </span>
              )}
            </div>
            
            <div className="flex-1 overflow-y-auto p-4 space-y-3 font-mono text-xs">
              {logs.map((log) => (
                <div 
                  key={log.id} 
                  className={`flex gap-3 items-start p-2.5 rounded-lg border border-transparent transition-all animate-in fade-in slide-in-from-bottom-2 ${
                    log.type === 'detect' ? 'bg-blue-500/5 border-blue-500/10 text-blue-200' :
                    log.type === 'empty' ? 'bg-emerald-500/5 border-emerald-500/10 text-emerald-200' :
                    'text-slate-400'
                  }`}
                >
                  <span className="text-slate-500 shrink-0">[{log.time}]</span>
                  <span className="leading-relaxed">{log.msg}</span>
                </div>
              ))}
              <div ref={logsEndRef} />
            </div>
          </div>

        </div>
      </div>
    </div>
  );
}