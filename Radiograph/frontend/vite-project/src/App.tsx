import { useEffect, useState, useRef } from 'react'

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
  Download,
  Upload,
  ChevronLeft,
  ChevronRight,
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

interface DriveInfo {
  device: string
  model: string
  firmware: string
  capacity: number | null
  temperature_celsius: number | null
  smart_enabled: boolean
  smart_supported: boolean
  smart_passed: boolean
  health_assessment: {
    status: string
    warnings: string[]
    critical: string[]
    recommendations: string[]
  }
  sector_information: {
    'Reallocated Sectors': number
    'Current Pending Sectors': number
    'Offline Uncorrectable Sectors': number
    'UDMA CRC Errors': number
  }
}

interface TemperatureInfo {
  temperatures: number[]
  available: boolean
  error?: string
}

interface GPUInfo {
  available: boolean
  name: string
  temperature_celsius: number
  memory_used_mb: number
  memory_total_mb: number
  utilization_percent: number | null
}

interface NetworkInfo {
  connected: boolean
  download_speed_mbps: number
  upload_speed_mbps: number
  total_downloaded_mb: number
  total_uploaded_mb: number
}

interface HealthAssessment {
  status: string
  warnings: string[]
  critical: string[]
  recommendations: string[]
}

interface HardwareHealth {
  cpu: HealthAssessment
  memory: HealthAssessment
  gpu: HealthAssessment
}

type ChartPoint = { time: string; value: number }

function App() {
  const [systemInfo, setSystemInfo] = useState<SystemInfo | null>(null)
  const [activeCard, setActiveCard] = useState(0)
  const [selectedCard, setSelectedCard] = useState<number | null>(null)
  const summaryGridRef = useRef<HTMLDivElement | null>(null)

  const [error, setError] = useState<string | null>(null)
  const [cpuData, setCpuData] = useState<ChartPoint[]>([])
  const [memoryData, setMemoryData] = useState<ChartPoint[]>([])
  const [cpuTemperatureData, setCpuTemperatureData] = useState<ChartPoint[]>([])
  const [diskData, setDiskData] = useState<ChartPoint[]>([])
  const [gpuData, setGpuData] = useState<ChartPoint[]>([])

  const [driveInfo, setDriveInfo] = useState<DriveInfo | null>(null)
  const [driveError, setDriveError] = useState<string | null>(null)
  const [temperatureInfo, setTemperatureInfo] = useState<TemperatureInfo | null>(null)
  const [gpuInfo, setGpuInfo] = useState<GPUInfo | null>(null)
  const [networkInfo, setNetworkInfo] = useState<NetworkInfo | null>(null)
  const [hardwareHealth, setHardwareHealth] = useState<HardwareHealth | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)

  const makeTimeLabel = () =>
    new Date().toLocaleTimeString([], {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    })

  useEffect(() => {
    const fetchSystemInfo = async () => {
      try {
        const response = await fetch('http://127.0.0.1:5000/api/system')
        if (!response.ok) throw new Error('Failed to fetch system information')

        const data: SystemInfo = await response.json()
        const time = makeTimeLabel()

        setSystemInfo(data)
        setError(null)
        setCpuData(previous => [...previous, { time, value: data.cpu.usage_percent }].slice(-20))
        setMemoryData(previous => [...previous, { time, value: data.memory.usage_percent }].slice(-20))
        setDiskData(previous => [...previous, { time, value: data.disk.usage_percent }].slice(-20))
      } catch {
        setError('Backend connection unavailable')
      }
    }

    fetchSystemInfo()
    const interval = setInterval(fetchSystemInfo, 2000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    const fetchDriveInfo = async () => {
      try {
        const response = await fetch('http://127.0.0.1:5000/api/drives/0')
        if (!response.ok) throw new Error('Failed to fetch drive information')
        const data: DriveInfo = await response.json()
        setDriveInfo(data)
        setDriveError(null)
      } catch {
        setDriveError('Unable to retrieve SMART information')
      }
    }

    fetchDriveInfo()
    const interval = setInterval(fetchDriveInfo, 10000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    const fetchTemperature = async () => {
      try {
        const response = await fetch('http://127.0.0.1:5000/api/temperature')
        if (!response.ok) throw new Error('Failed to fetch temperature')

        const data: TemperatureInfo = await response.json()
        setTemperatureInfo(data)

        if (data.available && data.temperatures.length > 0) {
          setCpuTemperatureData(previous => [
            ...previous,
            { time: makeTimeLabel(), value: data.temperatures[0] },
          ].slice(-20))
        }
      } catch (fetchError) {
        console.error('Temperature API error:', fetchError)
      }
    }

    fetchTemperature()
    const interval = setInterval(fetchTemperature, 5000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    const fetchGPUInfo = async () => {
      try {
        const response = await fetch('http://127.0.0.1:5000/api/gpu')
        if (!response.ok) throw new Error('Failed to fetch GPU information')

        const data: GPUInfo = await response.json()
        setGpuInfo(data)

        if (data.available) {
          setGpuData(previous => [
            ...previous,
            { time: makeTimeLabel(), value: data.temperature_celsius },
          ].slice(-20))
        }
      } catch (fetchError) {
        console.error('GPU API error:', fetchError)
      }
    }

    fetchGPUInfo()
    const interval = setInterval(fetchGPUInfo, 5000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    const fetchNetworkInfo = async () => {
      try {
        const response = await fetch('http://127.0.0.1:5000/api/network')
        if (!response.ok) throw new Error('Failed to fetch network information')
        const data: NetworkInfo = await response.json()
        setNetworkInfo(data)
      } catch (fetchError) {
        console.error('Network API error:', fetchError)
      }
    }

    fetchNetworkInfo()
    const interval = setInterval(fetchNetworkInfo, 2000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    const fetchHardwareHealth = async () => {
      try {
        const response = await fetch('http://127.0.0.1:5000/api/health')
        if (!response.ok) throw new Error('Failed to fetch hardware health')
        const data: HardwareHealth = await response.json()
        setHardwareHealth(data)
        setHealthError(null)
      } catch (fetchError) {
        setHealthError('Unable to retrieve hardware health assessment')
        console.error('Health API error:', fetchError)
      }
    }

    fetchHardwareHealth()
    const interval = setInterval(fetchHardwareHealth, 5000)
    return () => clearInterval(interval)
  }, [])

  const cpu = systemInfo?.cpu
  const memory = systemInfo?.memory
  const disk = systemInfo?.disk

const scrollToCard = (index: number) => {
  const safeIndex = Math.max(0, Math.min(4, index))
  const container = summaryGridRef.current
  if (!container) return

  const card = container.children[safeIndex] as HTMLElement | undefined

  if (card) {
    container.scrollTo({
      left: card.offsetLeft - container.offsetLeft,
      behavior: 'smooth',
    })
  }

  setActiveCard(safeIndex)
}

const handleCardClick = (index: number) => {
  if (selectedCard === index) {
    setSelectedCard(null)
  } else {
    setSelectedCard(index)
    scrollToCard(index)
  }
}

  const handleSummaryScroll = () => {
    const container = summaryGridRef.current
    if (!container) return

    const cards = Array.from(container.children) as HTMLElement[]
    let closestIndex = 0
    let closestDistance = Infinity

    cards.forEach((card, index) => {
      const distance = Math.abs(
        card.offsetLeft - container.offsetLeft - container.scrollLeft,
      )
      if (distance < closestDistance) {
        closestDistance = distance
        closestIndex = index
      }
    })
    setActiveCard(closestIndex)
  }

  const renderChart = () => {
    const chartSettings = {
      margin: { top: 8, right: 12, left: 0, bottom: 0 },
    }

    if (activeCard === 0) {
      return (
        <ChartPanel
          title="CPU Performance"
          description="Processor usage over time"
          current={cpu ? `${cpu.usage_percent.toFixed(1)}%` : '--'}
          data={cpuData}
          dataKey="value"
          color="#8b7cf6"
          domain={[0, 100]}
          unit="%"
          chartSettings={chartSettings}
        />
      )
    }

    if (activeCard === 1) {
      return (
        <ChartPanel
          title="Memory Usage"
          description="RAM utilization over time"
          current={memory ? `${memory.usage_percent.toFixed(1)}%` : '--'}
          data={memoryData}
          dataKey="value"
          color="#49a7e8"
          domain={[0, 100]}
          unit="%"
          chartSettings={chartSettings}
        />
      )
    }

    if (activeCard === 2) {
      return (
        <ChartPanel
          title="CPU Temperature"
          description="ACPI temperature reading over time"
          current={
            temperatureInfo?.available && temperatureInfo.temperatures.length > 0
              ? `${temperatureInfo.temperatures[0].toFixed(1)}°C`
              : '--'
          }
          data={cpuTemperatureData}
          dataKey="value"
          color="#d66262"
          unit="°C"
          chartSettings={chartSettings}
          emptyMessage="No CPU temperature readings available"
        />
      )
    }

    if (activeCard === 3) {
      return (
        <ChartPanel
          title="Disk Usage"
          description="Storage utilization over time"
          current={disk ? `${disk.usage_percent.toFixed(1)}%` : '--'}
          data={diskData}
          dataKey="value"
          color="#53c995"
          domain={[0, 100]}
          unit="%"
          chartSettings={chartSettings}
        />
      )
    }

    return (
      <ChartPanel
        title="GPU Temperature"
        description="Graphics card temperature over time"
        current={gpuInfo?.available ? `${gpuInfo.temperature_celsius}°C` : '--'}
        data={gpuData}
        dataKey="value"
        color="#f0ad70"
        unit="°C"
        chartSettings={chartSettings}
        emptyMessage="No GPU temperature readings available"
      />
    )
  }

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
            <button className="icon-button" aria-label="Search"><Search size={19} /></button>
            <button className="icon-button" aria-label="Notifications"><Bell size={19} /></button>
            <div className="avatar">PC</div>
          </div>
        </header>

        <div className="page-content">
          <section className="page-heading">
            <div>
              <p className="eyebrow">SYSTEM OVERVIEW</p>
              <h1>Dashboard</h1>
              <p className="subtitle">Monitor your computer's hardware in one place.</p>
            </div>
            <div className="live-indicator">
              <span className="status-dot"></span>
              {error ? 'DISCONNECTED' : systemInfo ? 'LIVE DATA' : 'CONNECTING'}
            </div>
          </section>

          {error && <p className="error-message">{error}</p>}

          <div className={`monitoring-layout ${selectedCard !== null ? 'has-selection' : ''}`}>
            <div className="summary-carousel">
              <button
                className="carousel-arrow carousel-arrow-left"
                onClick={() => scrollToCard(activeCard - 1)}
                disabled={activeCard === 0}
                aria-label="Previous hardware metric"
              >
                <ChevronLeft size={23} />
              </button>

              <section
                className="summary-grid"
                ref={summaryGridRef}
                onScroll={handleSummaryScroll}
              >
                <div className={`metric-card ${selectedCard === 0 ? 'selected' : ''}`}
                onClick={() => handleCardClick(0)}>
                  <div className="metric-top">
                    <span>CPU USAGE</span>
                    <div className="metric-icon purple"><Cpu size={19} /></div>
                  </div>
                  <div className="metric-value">
                    {cpu ? cpu.usage_percent.toFixed(1) : '--'}<span>%</span>
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill purple-fill" style={{ width: `${cpu?.usage_percent ?? 0}%` }} />
                  </div>
                  <p className="metric-note">Processor utilization</p>
                </div>

                <div className={`metric-card ${selectedCard === 1 ? 'selected' : ''}`}
                onClick={() => handleCardClick(1)}>
                  <div className="metric-top">
                    <span>MEMORY USAGE</span>
                    <div className="metric-icon blue"><MemoryStick size={19} /></div>
                  </div>
                  <div className="metric-value">
                    {memory ? memory.used_gb.toFixed(2) : '--'}<span> GB</span>
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill blue-fill" style={{ width: `${memory?.usage_percent ?? 0}%` }} />
                  </div>
                  <p className="metric-note">
                    Of {memory ? memory.total_gb.toFixed(2) : '--'} GB total memory
                  </p>
                </div>

                <div className={`metric-card ${selectedCard === 2 ? 'selected' : ''}`}
                onClick={() => handleCardClick(2)}>
                  <div className="metric-top">
                    <span>CPU TEMPERATURE</span>
                    <div className="metric-icon red"><Thermometer size={19} /></div>
                  </div>
                  <div className="metric-value">
                    {temperatureInfo?.available && temperatureInfo.temperatures.length > 0
                      ? temperatureInfo.temperatures[0].toFixed(1)
                      : '--'}
                    <span>°C</span>
                  </div>
                  <p className="metric-note">
                    {temperatureInfo?.available ? 'Live ACPI temperature reading' : 'Temperature unavailable'}
                  </p>
                </div>

                <div className={`metric-card ${selectedCard === 3 ? 'selected' : ''}`}
                onClick={() => handleCardClick(3)}>
                  <div className="metric-top">
                    <span>DISK USAGE</span>
                    <div className="metric-icon green"><HardDrive size={19} /></div>
                  </div>
                  <div className="metric-value">
                    {disk ? disk.used_gb.toFixed(2) : '--'}<span> GB</span>
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill green-fill" style={{ width: `${disk?.usage_percent ?? 0}%` }} />
                  </div>
                  <p className="metric-note">
                    Of {disk ? disk.total_gb.toFixed(2) : '--'} GB total capacity
                  </p>
                </div>

                <div className={`metric-card ${selectedCard === 4 ? 'selected' : ''}`}
                onClick={() => handleCardClick(4)}>
                  <div className="metric-top">
                    <span>GPU TEMPERATURE</span>
                    <div className="metric-icon orange"><Zap size={19} /></div>
                  </div>
                  <div className="metric-value">
                    {gpuInfo?.available ? gpuInfo.temperature_celsius : '--'}<span>°C</span>
                  </div>
                  <p className="metric-note">
                    {gpuInfo?.available
                      ? `${gpuInfo.memory_used_mb} / ${gpuInfo.memory_total_mb} MB VRAM`
                      : 'GPU information unavailable'}
                  </p>
                </div>
              </section>

              <button
                className="carousel-arrow carousel-arrow-right"
                onClick={() => scrollToCard(activeCard + 1)}
                disabled={activeCard === 4}
                aria-label="Next hardware metric"
              >
                <ChevronRight size={23} />
              </button>

              <div className="carousel-dots">
                {[0, 1, 2, 3, 4].map(index => (
                  <button
                    key={index}
                    className={`carousel-dot ${activeCard === index ? 'active' : ''}`}
                    onClick={() => scrollToCard(index)}
                    aria-label={`Show metric ${index + 1}`}
                  />
                ))}
              </div>
            </div>

            {selectedCard !== null && (
              <section className="charts-grid">
                {renderChart()}
              </section>
            )}
          </div>

          <section className="health-assessment-section">
            <div className="section-heading">
              <div>
                <h2>Hardware Health Assessment</h2>
                <p>Health status and recommendations for your components</p>
              </div>
            </div>

            {healthError && <p className="error-message">{healthError}</p>}

            {!hardwareHealth ? (
              <p>Loading hardware health assessment...</p>
            ) : (
              <div className="health-assessment-grid">
                {([
                  { key: 'cpu', label: 'Processor', icon: Cpu },
                  { key: 'memory', label: 'System Memory', icon: MemoryStick },
                  { key: 'gpu', label: 'Graphics Card', icon: Zap },
                ] as const).map(({ key, label, icon: Icon }) => {
                  const assessment = hardwareHealth[key]
                  return (
                    <div className="panel health-assessment-card" key={key}>
                      <div className="health-assessment-header">
                        <Icon size={22} />
                        <h3>{label}</h3>
                      </div>
                      <div className="health-assessment-status">
                        <strong>{assessment.status}</strong>
                      </div>

                      {assessment.critical.map((item, index) => (
                        <div className="health-notice" key={`critical-${index}`}>
                          <AlertTriangle size={17} />
                          <p>{item}</p>
                        </div>
                      ))}

                      {assessment.warnings.map((item, index) => (
                        <div className="recommendation-item" key={`warning-${index}`}>
                          <AlertTriangle size={17} />
                          <p>{item}</p>
                        </div>
                      ))}

                      <div className="health-recommendations">
                        <h3>Recommendations</h3>
                        {assessment.recommendations.map((item, index) => (
                          <div className="recommendation-item" key={index}>
                            <Activity size={17} />
                            <p>{item}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )
                })}

                {driveInfo && (
                  <div className="panel health-assessment-card">
                    <div className="health-assessment-header">
                      <HardDrive size={22} />
                      <h3>Storage Drive</h3>
                    </div>
                    <div className="health-assessment-status">
                      <strong>{driveInfo.health_assessment.status}</strong>
                    </div>

                    {driveInfo.health_assessment.critical.map((item, index) => (
                      <div className="health-notice" key={`drive-critical-${index}`}>
                        <AlertTriangle size={17} />
                        <p>{item}</p>
                      </div>
                    ))}

                    {driveInfo.health_assessment.warnings.map((item, index) => (
                      <div className="recommendation-item" key={`drive-warning-${index}`}>
                        <AlertTriangle size={17} />
                        <p>{item}</p>
                      </div>
                    ))}

                    <div className="health-recommendations">
                      <h3>Recommendations</h3>
                      {driveInfo.health_assessment.recommendations.map((item, index) => (
                        <div className="recommendation-item" key={index}>
                          <Activity size={17} />
                          <p>{item}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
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
                  <span>{memory ? `${memory.total_gb.toFixed(2)} GB RAM` : 'Loading memory...'}</span>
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
                  <span>{disk ? `${disk.total_gb.toFixed(2)} GB capacity` : 'Loading storage...'}</span>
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
                  <span>{gpuInfo?.available ? gpuInfo.name : 'GPU information unavailable'}</span>
                  {gpuInfo?.available && (
                    <span>{gpuInfo.temperature_celsius}°C · {gpuInfo.memory_used_mb} / {gpuInfo.memory_total_mb} MB VRAM</span>
                  )}
                </div>
                <div className="hardware-reading">
                  {gpuInfo?.available && gpuInfo.utilization_percent !== null
                    ? `${gpuInfo.utilization_percent}%`
                    : 'N/A'}
                  <small>Usage</small>
                </div>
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
                <div className="health-icon"><HardDrive size={23} /></div>
                <div>
                  <strong>
                    {driveInfo
                      ? driveInfo.health_assessment.status === 'GOOD'
                        ? 'Drive Health: GOOD'
                        : `Drive Health: ${driveInfo.health_assessment.status}`
                      : driveError || 'Checking drive health...'}
                  </strong>
                  <span>{driveInfo?.model ?? 'Waiting for SMART information'}</span>
                </div>
              </div>

              {driveInfo && (
                <>
                  <div className="network-row">
                    <Thermometer size={18} />
                    <span>SSD Temperature</span>
                    <strong>{driveInfo.temperature_celsius !== null ? `${driveInfo.temperature_celsius}°C` : 'Unavailable'}</strong>
                  </div>
                  <div className="network-row">
                    <Activity size={18} />
                    <span>SMART Status</span>
                    <strong>{driveInfo.smart_passed ? 'PASSED' : 'FAILED'}</strong>
                  </div>
                  <div className="network-row">
                    <HardDrive size={18} />
                    <span>Reallocated Sectors</span>
                    <strong>{driveInfo.sector_information['Reallocated Sectors']}</strong>
                  </div>
                  <div className="network-row">
                    <AlertTriangle size={18} />
                    <span>Pending Sectors</span>
                    <strong>{driveInfo.sector_information['Current Pending Sectors']}</strong>
                  </div>
                  <div className="network-row">
                    <AlertTriangle size={18} />
                    <span>UDMA CRC Errors</span>
                    <strong>{driveInfo.sector_information['UDMA CRC Errors']}</strong>
                  </div>

                  {driveInfo.health_assessment.critical.length > 0 && (
                    <div className="health-notice">
                      <AlertTriangle size={17} />
                      <p>{driveInfo.health_assessment.critical.join(', ')}</p>
                    </div>
                  )}

                  <div className="health-recommendations">
                    <h3>Health Recommendations</h3>
                    {driveInfo.health_assessment.recommendations.map((recommendation, index) => (
                      <div className="recommendation-item" key={index}>
                        <Activity size={17} />
                        <p>{recommendation}</p>
                      </div>
                    ))}
                  </div>
                </>
              )}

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

              <div className="network-row">
                <Wifi size={18} />
                <span>Network monitoring</span>
                <strong>
                  {networkInfo ? (networkInfo.connected ? 'Connected' : 'Disconnected') : 'Checking...'}
                </strong>
              </div>
              <div className="network-row">
                <Download size={18} />
                <span>Download Speed</span>
                <strong>{networkInfo ? `${networkInfo.download_speed_mbps} Mbps` : '--'}</strong>
              </div>
              <div className="network-row">
                <Upload size={18} />
                <span>Upload Speed</span>
                <strong>{networkInfo ? `${networkInfo.upload_speed_mbps} Mbps` : '--'}</strong>
              </div>
              <div className="network-row">
                <Download size={18} />
                <span>Total Downloaded</span>
                <strong>{networkInfo ? `${networkInfo.total_downloaded_mb} MB` : '--'}</strong>
              </div>
              <div className="network-row">
                <Upload size={18} />
                <span>Total Uploaded</span>
                <strong>{networkInfo ? `${networkInfo.total_uploaded_mb} MB` : '--'}</strong>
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

interface ChartPanelProps {
  title: string
  description: string
  current: string
  data: ChartPoint[]
  dataKey: string
  color: string
  domain?: [number, number]
  unit: string
  chartSettings: { margin: { top: number; right: number; left: number; bottom: number } }
  emptyMessage?: string
}

function ChartPanel({
  title,
  description,
  current,
  data,
  dataKey,
  color,
  domain,
  unit,
  chartSettings,
  emptyMessage,
}: ChartPanelProps) {
  const gradientId = `gradient-${title.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`

  return (
    <div className="panel chart-panel">
      <div className="panel-heading">
        <div>
          <h2>{title}</h2>
          <p>{description}</p>
        </div>
        <div className="chart-current">
          {current}
          <span>Current</span>
        </div>
      </div>

      <div className="chart">
        {data.length === 0 ? (
          <div className="chart-empty">{emptyMessage ?? 'Collecting live readings...'}</div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={chartSettings.margin}>
              <defs>
                <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={color} stopOpacity={0.3} />
                  <stop offset="100%" stopColor={color} stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="time" tickLine={false} axisLine={false} />
              <YAxis
                domain={domain ?? ['auto', 'auto']}
                tickLine={false}
                axisLine={false}
                tickFormatter={value => `${value}${unit}`}
              />
              <Tooltip
                formatter={(value) => [`${value ?? '--'}${unit}`, title]}
                labelStyle={{ color: '#e8eaf0' }}
              />
              <Area
                type="monotone"
                dataKey={dataKey}
                stroke={color}
                strokeWidth={2}
                fill={`url(#${gradientId})`}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  )
}

export default App
