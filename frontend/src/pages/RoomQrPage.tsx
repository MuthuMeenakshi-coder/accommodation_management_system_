import { useEffect, useState } from 'react'
import {
  Building2, ChevronDown, ChevronRight, Download, ExternalLink,
  Folder, FolderOpen, Printer,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../AuthContext'

export function RoomQrPage() {
  const { user } = useAuth()
  const isManagement = user?.role === 'admin' || user?.role === 'accommodation_manager'

  const [buildings, setBuildings] = useState<any[]>([])
  const [myRooms, setMyRooms] = useState<any[]>([])
  const [openFloors, setOpenFloors] = useState<Record<string, boolean>>({})
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const origin = window.location.origin
    if (isManagement) {
      api.roomQr.hierarchy(origin)
        .then(data => {
          setBuildings(data)
          const initial: Record<string, boolean> = {}
          if (data[0]?.floors?.[0]?.floor_id) {
            initial[data[0].floors[0].floor_id] = true
          }
          setOpenFloors(initial)
          setError('')
        })
        .catch(err => setError(err instanceof Error ? err.message : 'Unable to load room QR codes.'))
        .finally(() => setLoading(false))
    } else {
      api.roomQr.myRoom(origin)
        .then(data => {
          setMyRooms(data)
          setError('')
        })
        .catch(err => setError(err instanceof Error ? err.message : 'Unable to load your room QR code.'))
        .finally(() => setLoading(false))
    }
  }, [isManagement])

  const toggleFloor = (floorId: string) => {
    setOpenFloors(prev => ({ ...prev, [floorId]: !prev[floorId] }))
  }

  const setAllFloors = (expanded: boolean) => {
    const next: Record<string, boolean> = {}
    for (const b of buildings) {
      for (const f of b.floors || []) {
        next[f.floor_id] = expanded
      }
    }
    setOpenFloors(next)
  }

  const downloadSvg = (room: any) => {
    const blob = new Blob([room.svg], { type: 'image/svg+xml' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `room-${room.building_code}-F${room.floor_number}-${room.room_number}-qr.svg`
    a.click()
    URL.revokeObjectURL(url)
  }

  const renderRoomCard = (room: any) => (
    <article className="qr-card" key={room.room_id}>
      <div className="qr-meta">
        <p className="eyebrow">
          {room.building_code} · Floor {room.floor_number}
        </p>
        <h3>Room {room.room_number}</h3>
        <span className="muted" style={{ fontSize: 12, marginBottom: 0 }}>
          {room.room_type} · {room.gender_policy} · cap {room.capacity}
        </span>
      </div>
      <Link
        className="qr-svg-box"
        to={`/quick-maintenance/${room.room_id}`}
        title="Click to open quick maintenance complaint form"
        dangerouslySetInnerHTML={{ __html: room.svg }}
      />
      <div className="row-actions" style={{ justifyContent: 'center', width: '100%' }}>
        <button type="button" onClick={() => downloadSvg(room)}>
          <Download size={14} /> SVG
        </button>
        <Link className="qr-test-link" to={`/quick-maintenance/${room.room_id}`}>
          <ExternalLink size={14} /> {isManagement ? 'Open form' : 'Report issue'}
        </Link>
      </div>
      {window.location.hostname === 'localhost' && (
        <span className="muted" style={{ fontSize: 11, marginBottom: 0 }}>
          Click QR above or open via your machine&apos;s LAN IP to scan from a phone.
        </span>
      )}
    </article>
  )

  return (
    <section className="page">
      <div className="page-heading with-actions">
        <div>
          <p className="eyebrow">
            {isManagement ? 'Maintenance self-service · Admin & management' : 'Resident room self-service'}
          </p>
          <h1>{isManagement ? 'Room QR code folders' : 'My room QR code'}</h1>
        </div>
        {isManagement && (
          <div className="actions">
            <button type="button" className="secondary-button" onClick={() => setAllFloors(true)}>
              Expand all
            </button>
            <button type="button" className="secondary-button" onClick={() => setAllFloors(false)}>
              Collapse all
            </button>
            <button type="button" className="secondary-button" onClick={() => window.print()}>
              <Printer size={15} /> Print posters
            </button>
          </div>
        )}
      </div>

      {error && <div className="form-error page-error">{error}</div>}

      {loading ? (
        <div className="empty-card"><p>Loading QR codes...</p></div>
      ) : !isManagement ? (
        myRooms.length === 0 ? (
          <div className="empty-card">
            <h2>No room assigned yet</h2>
            <p>Once an active or reserved room allocation is assigned to you, your room QR code will appear here.</p>
          </div>
        ) : (
          <div className="qr-grid">
            {myRooms.map(renderRoomCard)}
          </div>
        )
      ) : buildings.length === 0 ? (
        <div className="empty-card"><p>No active rooms found.</p></div>
      ) : (
        <div className="qr-tree">
          {buildings.map(building => (
            <div className="qr-building-group" key={building.building_id}>
              <div className="qr-building-header">
                <div className="qr-building-title">
                  <Building2 size={20} color="#2e73d2" />
                  <div>
                    <p className="eyebrow" style={{ marginBottom: 2 }}>{building.building_code}</p>
                    <h2>{building.building_name}</h2>
                  </div>
                  <span className="qr-folder-count">
                    {(building.floors || []).length} floors · {building.room_count} rooms
                  </span>
                </div>
              </div>

              <div className="qr-folder-list">
                {(building.floors || []).map((floor: any) => {
                  const isOpen = !!openFloors[floor.floor_id]
                  const floorLabel = floor.floor_name
                    ? `Floor ${floor.floor_number} · ${floor.floor_name}`
                    : `Floor ${floor.floor_number}`
                  return (
                    <div className="qr-folder" key={floor.floor_id}>
                      <div
                        className="qr-folder-header"
                        onClick={() => toggleFloor(floor.floor_id)}
                      >
                        <button
                          type="button"
                          className="qr-folder-toggle"
                          aria-expanded={isOpen}
                        >
                          {isOpen ? <ChevronDown size={17} /> : <ChevronRight size={17} />}
                          {isOpen ? <FolderOpen size={18} color="#2e73d2" /> : <Folder size={18} color="#2e73d2" />}
                          <span>{floorLabel}</span>
                          <span className="qr-folder-count">{floor.room_count} rooms</span>
                        </button>
                      </div>

                      {isOpen && (
                        <div className="qr-folder-body">
                          <div className="qr-grid">
                            {(floor.rooms || []).map(renderRoomCard)}
                          </div>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

