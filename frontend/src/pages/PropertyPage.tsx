import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Search } from 'lucide-react'
import { api, listAll } from '../api'
import { useAuth } from '../AuthContext'
import { CrudPage, type SelectOption } from '../components/CrudPage'

export function PropertyPage() {
  const [tab, setTab] = useState<'buildings' | 'floors' | 'rooms' | 'beds' | 'available'>('buildings')
  const { user } = useAuth()
  const canModify = user?.role === 'admin'

  const [buildings, setBuildings] = useState<any[]>([])
  const [floors, setFloors] = useState<any[]>([])
  const [rooms, setRooms] = useState<any[]>([])

  // Search vacant beds state
  const [startDate, setStartDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [endDate, setEndDate] = useState('')
  const [gender, setGender] = useState('')
  const [roomType, setRoomType] = useState('')
  const [buildingId, setBuildingId] = useState('')
  const [availableBeds, setAvailableBeds] = useState<any[]>([])
  const [searchError, setSearchError] = useState('')
  const [searching, setSearching] = useState(false)

  const loadHierarchy = useCallback(async () => {
    try {
      const [b, f, r] = await Promise.all([
        listAll(api.buildings.list, { include_inactive: true }),
        listAll(api.floors.list),
        listAll(api.rooms.list),
      ])
      setBuildings(b)
      setFloors(f)
      setRooms(r)
    } catch {
      // Handled inside tabs
    }
  }, [])

  useEffect(() => {
    void loadHierarchy()
  }, [loadHierarchy, tab])

  const buildingMap = useMemo(() => new Map(buildings.map(b => [b.id, b])), [buildings])
  const floorMap = useMemo(() => new Map(floors.map(f => [f.id, f])), [floors])
  const roomMap = useMemo(() => new Map(rooms.map(r => [r.id, r])), [rooms])

  const buildingOptions: SelectOption[] = buildings
    .filter(b => b.is_active)
    .map(b => ({ value: b.id, label: `${b.code} — ${b.name}` }))

  const floorOptions: SelectOption[] = floors.map(f => {
    const b = buildingMap.get(f.building_id)
    return { value: f.id, label: `${b ? b.code : 'Building'} · Floor ${f.floor_number}${f.name ? ` (${f.name})` : ''}` }
  })

  const roomOptions: SelectOption[] = rooms.map(r => {
    const f = floorMap.get(r.floor_id)
    const b = f ? buildingMap.get(f.building_id) : undefined
    return { value: r.id, label: `${b ? b.code : ''} · Floor ${f ? f.floor_number : '?'} · Room ${r.room_number} (${r.gender_policy})` }
  })

  const runAvailableSearch = async (e?: FormEvent) => {
    e?.preventDefault()
    setSearching(true)
    setSearchError('')
    try {
      const data = await api.beds.available({
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        gender: gender || undefined,
        room_type: roomType || undefined,
        building_id: buildingId || undefined,
      })
      setAvailableBeds(data)
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : 'Unable to search available beds.')
    } finally {
      setSearching(false)
    }
  }

  useEffect(() => {
    if (tab === 'available') {
      void runAvailableSearch()
    }
  }, [tab])

  return (
    <>
      <div className="module-tabs">
        {(['buildings', 'floors', 'rooms', 'beds', 'available'] as const).map(value => (
          <button
            key={value}
            className={tab === value ? 'active' : ''}
            onClick={() => setTab(value)}
          >
            {value === 'available' ? 'Vacant beds search' : value}
          </button>
        ))}
      </div>

      {tab === 'buildings' && (
        <CrudPage
          title="Buildings"
          eyebrow="Property management"
          columns={[
            { key: 'code', label: 'Code' },
            { key: 'name', label: 'Name' },
            { key: 'address', label: 'Address' },
            { key: 'worksite_distance_km', label: 'Distance km' },
            { key: 'gender_policy', label: 'Gender policy' },
            { key: 'is_active', label: 'Active' },
          ]}
          fields={[
            { name: 'code', label: 'Code', required: true },
            { name: 'name', label: 'Name', required: true },
            { name: 'address', label: 'Address', required: true },
            { name: 'worksite_distance_km', label: 'Worksite distance km', type: 'number' },
            { name: 'gender_policy', label: 'Gender policy', options: ['mixed', 'male', 'female'] },
          ]}
          editFields={[
            { name: 'code', label: 'Code' },
            { name: 'name', label: 'Name' },
            { name: 'address', label: 'Address' },
            { name: 'worksite_distance_km', label: 'Worksite distance km', type: 'number' },
            { name: 'gender_policy', label: 'Gender policy', options: ['mixed', 'male', 'female'] },
            { name: 'is_active', label: 'Active', options: ['true', 'false'] },
          ]}
          load={() => listAll(api.buildings.list, { include_inactive: true })}
          create={canModify ? api.buildings.create : undefined}
          update={canModify ? api.buildings.update : undefined}
          remove={canModify ? api.buildings.remove : undefined}
        />
      )}

      {tab === 'floors' && (
        <CrudPage
          title="Floors"
          eyebrow="Property management"
          columns={[
            {
              key: 'building_id',
              label: 'Building',
              render: row => {
                const b = buildingMap.get(row.building_id)
                return b ? `${b.code} — ${b.name}` : row.building_id
              },
            },
            { key: 'floor_number', label: 'Floor' },
            { key: 'name', label: 'Name' },
          ]}
          fields={[
            { name: 'building_id', label: 'Building', selectOptions: buildingOptions, required: true },
            { name: 'floor_number', label: 'Floor number', type: 'number', required: true },
            { name: 'name', label: 'Name' },
          ]}
          editFields={[
            { name: 'floor_number', label: 'Floor number', type: 'number' },
            { name: 'name', label: 'Name' },
          ]}
          load={() => listAll(api.floors.list)}
          create={canModify ? api.floors.create : undefined}
          update={canModify ? api.floors.update : undefined}
          remove={canModify ? api.floors.remove : undefined}
        />
      )}

      {tab === 'rooms' && (
        <CrudPage
          title="Rooms"
          eyebrow="Property management"
          columns={[
            {
              key: 'floor_id',
              label: 'Location',
              render: row => {
                const f = floorMap.get(row.floor_id)
                const b = f ? buildingMap.get(f.building_id) : undefined
                return `${b ? b.code : '—'} · Floor ${f ? f.floor_number : '?'}`
              },
            },
            { key: 'room_number', label: 'Room' },
            { key: 'room_type', label: 'Type' },
            { key: 'capacity', label: 'Capacity' },
            { key: 'gender_policy', label: 'Gender policy' },
            { key: 'amenities', label: 'Amenities' },
            { key: 'status', label: 'Status' },
          ]}
          fields={[
            { name: 'floor_id', label: 'Floor', selectOptions: floorOptions, required: true },
            { name: 'room_number', label: 'Room number', required: true },
            { name: 'room_type', label: 'Room type', required: true },
            { name: 'capacity', label: 'Capacity', type: 'number', required: true },
            { name: 'gender_policy', label: 'Gender policy', options: ['mixed', 'male', 'female'] },
            { name: 'amenities', label: 'Amenities' },
            { name: 'status', label: 'Status', options: ['available', 'under_maintenance', 'inactive'] },
          ]}
          editFields={[
            { name: 'room_number', label: 'Room number' },
            { name: 'room_type', label: 'Room type' },
            { name: 'capacity', label: 'Capacity', type: 'number' },
            { name: 'gender_policy', label: 'Gender policy', options: ['mixed', 'male', 'female'] },
            { name: 'amenities', label: 'Amenities' },
            { name: 'status', label: 'Status', options: ['available', 'occupied', 'under_maintenance', 'inactive'] },
          ]}
          load={() => listAll(api.rooms.list)}
          create={canModify ? api.rooms.create : undefined}
          update={canModify ? api.rooms.update : undefined}
          remove={canModify ? api.rooms.remove : undefined}
        />
      )}

      {tab === 'beds' && (
        <CrudPage
          title="Beds"
          eyebrow="Property management"
          columns={[
            {
              key: 'room_id',
              label: 'Room',
              render: row => {
                const r = roomMap.get(row.room_id)
                const f = r ? floorMap.get(r.floor_id) : undefined
                const b = f ? buildingMap.get(f.building_id) : undefined
                return r ? `${b ? b.code : ''} · Room ${r.room_number}` : row.room_id
              },
            },
            { key: 'bed_number', label: 'Bed' },
            { key: 'monthly_rent', label: 'Monthly rent' },
            { key: 'status', label: 'Status' },
          ]}
          fields={[
            { name: 'room_id', label: 'Room', selectOptions: roomOptions, required: true },
            { name: 'bed_number', label: 'Bed number', required: true },
            { name: 'monthly_rent', label: 'Monthly rent', type: 'number', required: true },
            { name: 'status', label: 'Status', options: ['available', 'under_maintenance', 'inactive'] },
          ]}
          editFields={[
            { name: 'bed_number', label: 'Bed number' },
            { name: 'monthly_rent', label: 'Monthly rent', type: 'number' },
            { name: 'status', label: 'Status', options: ['available', 'occupied', 'reserved', 'under_maintenance', 'inactive'] },
          ]}
          load={() => listAll(api.beds.list)}
          create={canModify ? api.beds.create : undefined}
          update={canModify ? api.beds.update : undefined}
          remove={canModify ? api.beds.remove : undefined}
        />
      )}

      {tab === 'available' && (
        <section className="page">
          <div className="page-heading">
            <div><p className="eyebrow">Availability search</p><h1>Vacant beds</h1></div>
          </div>

          <form className="data-form" onSubmit={runAvailableSearch}>
            <label>
              Start date
              <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} />
            </label>
            <label>
              End date (optional)
              <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} />
            </label>
            <label>
              Gender policy
              <select value={gender} onChange={e => setGender(e.target.value)}>
                <option value="">Any policy</option>
                <option value="male">Male / Mixed</option>
                <option value="female">Female / Mixed</option>
                <option value="other">Other (Mixed only)</option>
              </select>
            </label>
            <label>
              Room type
              <select value={roomType} onChange={e => setRoomType(e.target.value)}>
                <option value="">Any room type</option>
                <option value="single">Single</option>
                <option value="double">Double</option>
                <option value="shared">Shared</option>
              </select>
            </label>
            <label>
              Building
              <select value={buildingId} onChange={e => setBuildingId(e.target.value)}>
                <option value="">All active buildings</option>
                {buildingOptions.map(opt => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </label>
            <div className="form-actions">
              <button className="primary-button compact" type="submit" disabled={searching}>
                <Search size={15} /> {searching ? 'Searching...' : 'Find vacant beds'}
              </button>
            </div>
          </form>

          {searchError && <div className="form-error page-error">{searchError}</div>}

          <div className="table-card">
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Building</th>
                    <th>Floor</th>
                    <th>Room</th>
                    <th>Amenities</th>
                    <th>Gender policy</th>
                    <th>Bed</th>
                    <th>Monthly rent</th>
                  </tr>
                </thead>
                <tbody>
                  {searching ? (
                    <tr><td colSpan={7} className="table-state">Searching available beds...</td></tr>
                  ) : availableBeds.length === 0 ? (
                    <tr><td colSpan={7} className="table-state">No vacant beds match the selected criteria</td></tr>
                  ) : availableBeds.map(bed => {
                    const room = roomMap.get(bed.room_id)
                    const floor = room ? floorMap.get(room.floor_id) : undefined
                    const building = floor ? buildingMap.get(floor.building_id) : undefined
                    return (
                      <tr key={bed.id}>
                        <td>{building ? `${building.code} — ${building.name}` : '—'}</td>
                        <td>{floor ? `Floor ${floor.floor_number}` : '—'}</td>
                        <td>{room ? `${room.room_number} (${room.room_type})` : bed.room_id}</td>
                        <td>{room?.amenities || '—'}</td>
                        <td><span className="status-chip">{room?.gender_policy ?? '—'}</span></td>
                        <td><strong>{bed.bed_number}</strong></td>
                        <td>{bed.monthly_rent}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}
    </>
  )
}
