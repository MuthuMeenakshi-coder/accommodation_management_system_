import { api } from '../api'
import { useAuth } from '../AuthContext'
import { CrudPage } from '../components/CrudPage'

export function HiringPlansPage(){
 const {user}=useAuth(); const canManage=user?.role==='admin'||user?.role==='accommodation_manager'; const isAdmin=user?.role==='admin'
 return <CrudPage title="Hiring plans" eyebrow="Workforce planning" columns={[{key:'department',label:'Department'},{key:'planned_headcount',label:'Headcount'},{key:'expected_start_date',label:'Start date'},{key:'worksite',label:'Worksite'},{key:'notes',label:'Notes'}]} fields={[{name:'department',label:'Department',required:true},{name:'planned_headcount',label:'Planned headcount',type:'number',required:true},{name:'expected_start_date',label:'Expected start date',type:'date',required:true},{name:'worksite',label:'Worksite',required:true},{name:'notes',label:'Notes'}]}  load={api.hiringPlans.list} create={canManage?api.hiringPlans.create:undefined} update={canManage?api.hiringPlans.update:undefined} remove={isAdmin?api.hiringPlans.remove:undefined}/>}
