import { useNavigate } from 'react-router-dom'
import { useAuth } from '../../context/useAuth'
import Sidebar from './Sidebar'
import Topbar from './Topbar'

export default function AppLayout({ children }) {
    const { user, logout } = useAuth()
    const navigate = useNavigate()

    const handleLogout = () => {
        logout()
        navigate('/login', { replace: true })
    }

    return (
        <div className="flex min-h-screen bg-[#F4F4F2]">
            <div className="hidden md:block">
                <Sidebar />
            </div>

            <div className="flex min-w-0 flex-1 flex-col">
                <Topbar user={user} onLogout={handleLogout} />

                <main className="flex-1 p-5 md:p-8">
                {children}
                </main>
            </div>
        </div>
    )
}