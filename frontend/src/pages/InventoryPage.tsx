import { useEffect, useMemo, useState } from 'react'
import { useAuth } from '../AuthContext'
import { api } from '../api'
import { CrudPage, type SelectOption } from '../components/CrudPage'

export function InventoryPage() {
  const [tab, setTab] = useState<'items' | 'handovers'>('items')
  const { user } = useAuth()
  const canManage = user?.role === 'admin' || user?.role === 'accommodation_manager'

  const [rooms, setRooms] = useState<any[]>([])
  const [items, setItems] = useState<any[]>([])
  const [allocations, setAllocations] = useState<any[]>([])

  useEffect(() => {
    const loadRef = async () => {
      try {
        const [r, it, al] = await Promise.all([
          api.rooms.list({ limit: 100 }),
          api.inventory.items({ limit: 100 }),
          api.allocations.list({ status: 'active', limit: 100 }).catch(() => []),
        ])
        setRooms(r)
        setItems(it)
        setAllocations(al)
      } catch {
        // Ignore lookup error
      }
    }
    void loadRef()
  }, [tab])

  const roomMap = useMemo(() => new Map(rooms.map(r => [r.id, r])), [rooms])
  const itemMap = useMemo(() => new Map(items.map(i => [i.id, i])), [items])

  const roomOptions: SelectOption[] = rooms.map(r => ({
    value: r.id,
    label: `Room ${r.room_number} (${r.room_type})`,
  }))

  const itemOptions: SelectOption[] = items.map(i => ({
    value: i.id,
    label: `${i.asset_tag} — ${i.item_name} (stock: ${i.quantity})`,
  }))

  const allocationOptions: SelectOption[] = allocations.map(a => ({
    value: a.id,
    label: `Alloc ${a.id.slice(0, 8)} · Start ${a.start_date} · ₹${a.monthly_rent}`,
  }))

  return (
    <>
      <div className="module-tabs">
        <button className={tab === 'items' ? 'active' : ''} onClick={() => setTab('items')}>Items</button>
        <button className={tab === 'handovers' ? 'active' : ''} onClick={() => setTab('handovers')}>Handovers</button>
      </div>
      {tab === 'items' ? (
        <CrudPage
          title="Inventory"
          eyebrow="Asset management"
          columns={[
            { key: 'asset_tag', label: 'Asset tag' },
            { key: 'item_name', label: 'Item' },
            { key: 'category', label: 'Category' },
            { key: 'quantity', label: 'Quantity' },
            {
              key: 'room_id',
              label: 'Room',
              render: row => row.room_id ? (roomMap.get(row.room_id)?.room_number ? `Room ${roomMap.get(row.room_id).room_number}` : row.room_id) : 'General stock',
            },
          ]}
          fields={[
            { name: 'asset_tag', label: 'Asset tag', required: true },
            { name: 'item_name', label: 'Item name', required: true },
            { name: 'category', label: 'Category', required: true },
            { name: 'quantity', label: 'Quantity', type: 'number', required: true },
            { name: 'room_id', label: 'Room (optional)', selectOptions: roomOptions },
            { name: 'notes', label: 'Notes' },
          ]}
          editFields={[
            { name: 'item_name', label: 'Item name' },
            { name: 'category', label: 'Category' },
            { name: 'quantity', label: 'Quantity', type: 'number' },
            { name: 'room_id', label: 'Room (optional)', selectOptions: roomOptions },
            { name: 'notes', label: 'Notes' },
          ]}
          load={() => api.inventory.items({ limit: 100 })}
          create={canManage ? api.inventory.createItem : undefined}
          update={canManage ? api.inventory.updateItem : undefined}
          remove={user?.role === 'admin' ? api.inventory.removeItem : undefined}
        />
      ) : (
        <CrudPage
          title="Inventory handovers"
          eyebrow="Asset management"
          columns={[
            { key: 'allocation_id', label: 'Allocation', render: row => row.allocation_id?.slice(0, 8) || '—' },
            {
              key: 'inventory_item_id',
              label: 'Item',
              render: row => {
                const it = itemMap.get(row.inventory_item_id)
                return it ? `${it.asset_tag} — ${it.item_name}` : row.inventory_item_id
              },
            },
            { key: 'handover_type', label: 'Type' },
            { key: 'quantity', label: 'Quantity' },
            { key: 'condition', label: 'Condition' },
            { key: 'handed_over_at', label: 'Date', render: row => row.handed_over_at ? new Date(row.handed_over_at).toLocaleDateString() : '—' },
          ]}
          fields={[
            { name: 'allocation_id', label: 'Active Allocation', selectOptions: allocationOptions, required: true },
            { name: 'inventory_item_id', label: 'Inventory Item', selectOptions: itemOptions, required: true },
            { name: 'handover_type', label: 'Handover type', required: true, options: ['check_in', 'check_out'] },
            { name: 'quantity', label: 'Quantity', type: 'number', required: true },
            { name: 'condition', label: 'Condition', required: true, options: ['new', 'good', 'damaged', 'missing'] },
            { name: 'notes', label: 'Notes' },
          ]}
          load={() => api.inventory.handovers({ limit: 100 })}
          create={canManage ? api.inventory.createHandover : undefined}
        />
      )}
    </>
  )
}
