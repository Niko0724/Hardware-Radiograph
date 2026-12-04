
import { useEffect, useState } from 'react'

import {
  Activity,
  Cpu,
  HardDrive,
  MemoryStick,
  Thermometer,
  Wifi,
  LayoutDashboard,
  Settings,
  Bell,
  Search,
  Zap,
  AlertTriangle,
} from 'lucide-react'

import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from 'recharts'

import './App.css'

interface SystemInfo {
  cpu: {
    name: string
    usage_percent: number
    physical_cores: number
    logical_cores: number
    frequency_mhz: number | null
  }
  memory: {
    total_gb: number
    used_gb: number
    available_gb: number
    usage_percent: number
  }
  disk: {
    total_gb: number
    used_gb: number
    free_gb: number
    usage_percent: number
  }
}

function App() {
  const [systemInfo, setSystemInfo] = useState<SystemInfo | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [cpuData, setCpuData] = useState<{ time: string; usage: number }[]>([])
  const [memoryData, setMemoryData] = useState<{ time: string; usage: number }[]>([])

  useEffect(() => {
    const fetchSystemInfo = async () => {
      try {
        const response = await fetch('http://127.0.0.1:5000/api/system')

        if (!response.ok) {
          throw new Error('Failed to fetch system information')
        }

        const data: SystemInfo = await response.json()

        setSystemInfo(data)
        setError(null)

        const time = new Date().toLocaleTimeString([], {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        })

        setCpuData(previous => [
          ...previous,
          { time, usage: data.cpu.usage_percent },
        ].slice(-20))

        setMemoryData(previous => [
          ...previous,
          { time, usage: data.memory.usage_percent },
        ].slice(-20))

      } catch {
        setError('Backend connection unavailable')
      }
    }

    fetchSystemInfo()

    const interval = setInterval(fetchSystemInfo, 2000)

    return () => clearInterval(interval)
  }, [])

  const cpu = systemInfo?.cpu
  const memory = systemInfo?.memory
  const disk = systemInfo?.disk

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon"><Activity size={23} /></div>
          <span>radiograph<span className="brand-dot">.</span></span>
        </div>

        <div className="nav-label">MENU</div>

        <nav>
          <a className="nav-item active" href="#">
            <LayoutDashboard size={18} /> Dashboard
          </a>
          <a className="nav-item" href="#hardware">
            <Cpu size={18} /> Hardware
          </a>
          <a className="nav-item" href="#storage">
            <HardDrive size={18} /> Storage
          </a>
        </nav>

        <div className="sidebar-bottom">
          <a className="nav-item" href="#settings">
            <Settings size={18} /> Settings
          </a>

          <div className="system-status">
            <span className="status-dot"></span>
            <div>
              <strong>System online</strong>
              <small>Local monitoring</small>
            </div>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">Overview <span>/</span> Dashboard</div>

          <div className="topbar-actions">
            <button className="icon-button" aria-label="Search">
              <Search size={19} />
            </button>
            <button className="icon-button" aria-label="Notifications">
              <Bell size={19} />
            </button>
            <div className="avatar">PC</div>
          </div>
        </header>

        <div className="page-content">
          <section className="page-heading">
            <div>
              <p className="eyebrow">SYSTEM OVERVIEW</p>
              <h1>Dashboard</h1>
              <p className="subtitle">
                Monitor your computer's hardware in one place.
              </p>
            </div>

            <div className="live-indicator">
              <span className="status-dot"></span>
              {error ? 'DISCONNECTED' : systemInfo ? 'LIVE DATA' : 'CONNECTING'}
            </div>
          </section>

          {error && <p>{error}</p>}

          <section className="summary-grid">
            <div className="metric-card">
              <div className="metric-top">
                <span>CPU USAGE</span>
                <div className="metric-icon purple"><Cpu size={19} /></div>
              </div>

              <div className="metric-value">
                {cpu ? cpu.usage_percent.toFixed(1) : '--'}<span>%</span>
              </div>

              <div className="progress-track">
                <div
                  className="progress-fill purple-fill"
                  style={{ width: `${cpu?.usage_percent ?? 0}%` }}
                />
              </div>

              <p className="metric-note">Processor utilization</p>
            </div>

            <div className="metric-card">
              <div className="metric-top">
                <span>MEMORY USAGE</span>
                <div className="metric-icon blue"><MemoryStick size={19} /></div>
              </div>

              <div className="metric-value">
                {memory ? memory.used_gb.toFixed(2) : '--'}<span> GB</span>
              </div>

              <div className="progress-track">
                <div
                  className="progress-fill blue-fill"
                  style={{ width: `${memory?.usage_percent ?? 0}%` }}
                />
              </div>

              <p className="metric-note">
                Of {memory ? memory.total_gb.toFixed(2) : '--'} GB total memory
              </p>
            </div>

            <div className="metric-card">
              <div className="metric-top">
                <span>CPU TEMPERATURE</span>
                <div className="metric-icon orange"><Thermometer size={19} /></div>
              </div>

              <div className="metric-value">--<span>°C</span></div>
              <p className="metric-note">Temperature sensor not connected</p>
            </div>

            <div className="metric-card">
              <div className="metric-top">
                <span>DISK USAGE</span>
                <div className="metric-icon green"><HardDrive size={19} /></div>
              </div>

              <div className="metric-value">
                {disk ? disk.used_gb.toFixed(2) : '--'}<span> GB</span>
              </div>

              <div className="progress-track">
                <div
                  className="progress-fill green-fill"
                  style={{ width: `${disk?.usage_percent ?? 0}%` }}
                />
              </div>

              <p className="metric-note">
                Of {disk ? disk.total_gb.toFixed(2) : '--'} GB total capacity
              </p>
            </div>
          </section>

          <section className="charts-grid">
            <div className="panel chart-panel">
              <div className="panel-heading">
                <div>
                  <h2>CPU Performance</h2>
                  <p>Processor usage over time</p>
                </div>
                <div className="chart-current">
                  {cpu ? `${cpu.usage_percent.toFixed(1)}%` : '--'}
                  <span>Current</span>
                </div>
              </div>

              <div className="chart">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={cpuData}>
                    <defs>
                      <linearGradient id="cpuGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#8b7cf6" stopOpacity={0.3} />
                        <stop offset="100%" stopColor="#8b7cf6" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <XAxis dataKey="time" tickLine={false} axisLine={false} />
                    <YAxis domain={[0, 100]} tickLine={false} axisLine={false} />
                    <Tooltip />
                    <Area
                      type="monotone"
                      dataKey="usage"
                      stroke="#8b7cf6"
                      strokeWidth={2}
                      fill="url(#cpuGradient)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="panel chart-panel">
              <div className="panel-heading">
                <div>
                  <h2>Memory Usage</h2>
                  <p>RAM utilization over time</p>
                </div>
                <div className="chart-current">
                  {memory ? `${memory.usage_percent.toFixed(1)}%` : '--'}
                  <span>Current</span>
                </div>
              </div>

              <div className="chart">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={memoryData}>
                    <defs>
                      <linearGradient id="memoryGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#49a7e8" stopOpacity={0.3} />
                        <stop offset="100%" stopColor="#49a7e8" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <XAxis dataKey="time" tickLine={false} axisLine={false} />
                    <YAxis domain={[0, 100]} tickLine={false} axisLine={false} />
                    <Tooltip />
                    <Area
                      type="monotone"
                      dataKey="usage"
                      stroke="#49a7e8"
                      strokeWidth={2}
                      fill="url(#memoryGradient)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </section>

          <section className="bottom-grid" id="hardware">
            <div className="panel hardware-panel">
              <div className="section-heading">
                <div>
                  <h2>Hardware Overview</h2>
                  <p>Detected system components</p>
                </div>
                <span className="view-label">LIVE</span>
              </div>

              <div className="hardware-row">
                <div className="hardware-icon purple"><Cpu size={20} /></div>
                <div className="hardware-info">
                  <strong>Processor</strong>
                  <span>{cpu?.name ?? 'Loading processor...'}</span>
                </div>
                <div className="hardware-reading">
                  {cpu ? `${cpu.usage_percent.toFixed(1)}%` : '--'}
                  <small>Usage</small>
                </div>
              </div>

              <div className="hardware-row">
                <div className="hardware-icon blue"><MemoryStick size={20} /></div>
                <div className="hardware-info">
                  <strong>System Memory</strong>
                  <span>
                    {memory ? `${memory.total_gb.toFixed(2)} GB RAM` : 'Loading memory...'}
                  </span>
                </div>
                <div className="hardware-reading">
                  {memory ? `${memory.usage_percent.toFixed(1)}%` : '--'}
                  <small>Used</small>
                </div>
              </div>

              <div className="hardware-row">
                <div className="hardware-icon green"><HardDrive size={20} /></div>
                <div className="hardware-info">
                  <strong>Storage Drive</strong>
                  <span>
                    {disk ? `${disk.total_gb.toFixed(2)} GB capacity` : 'Loading storage...'}
                  </span>
                </div>
                <div className="hardware-reading">
                  {disk ? `${disk.usage_percent.toFixed(1)}%` : '--'}
                  <small>Used</small>
                </div>
              </div>

              <div className="hardware-row">
                <div className="hardware-icon orange"><Zap size={20} /></div>
                <div className="hardware-info">
                  <strong>Graphics</strong>
                  <span>GPU monitoring not connected yet</span>
                </div>
                <div className="hardware-reading">—<small>Usage</small></div>
              </div>
            </div>

            <div className="panel health-panel" id="storage">
              <div className="section-heading">
                <div>
                  <h2>System Health</h2>
                  <p>Monitoring information</p>
                </div>
              </div>

              <div className="health-status">
                <div className="health-icon"><Activity size={23} /></div>
                <div>
                  <strong>{systemInfo ? 'System connected' : 'Awaiting live scan'}</strong>
                  <span>
                    {systemInfo
                      ? 'CPU, memory, and disk monitoring active.'
                      : 'Waiting for hardware information.'}
                  </span>
                </div>
              </div>

              <div className="health-notice">
                <AlertTriangle size={17} />
                <p>
                  CPU temperature and SMART drive health are not displayed here yet.
                  They require separate monitoring data.
                </p>
              </div>

              <div className="network-row">
                <Wifi size={18} />
                <span>Network monitoring</span>
                <strong>Not connected</strong>
              </div>
            </div>
          </section>

          <footer className="footer">
            <span>RADIOGRAPH <span className="brand-dot">·</span> HARDWARE MONITOR</span>
            <span>Local hardware monitoring · Live readings</span>
          </footer>
        </div>
      </main>
    </div>
  )
}

export default App
