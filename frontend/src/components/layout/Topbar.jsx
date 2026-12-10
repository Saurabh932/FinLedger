import { LogOut, UserCircle } from 'lucide-react'

export default function Topbar({ user, onLogout }) {
    return (
        <header className='flex h-20 items-center justify-between border-b border-[#E5E3DF]'>
            <div>
                <p className='text-sm font-medium text-[#252525]'>Workspace</p>
                <p className='text-xs text-[#77736F]'>Manage your finances</p>
            </div>

            <div className='flex items-center gap-5'>
                <div className='hidden items-center gap-3 sm:flex'>
                    <UserCircle size={22} className="text-[#E85028]" />
                    <div>
                        <p className='text-sm font-medium text-[#252525]'>
                            {user?.full_name || 'User'}
                        </p>
                        <p className='text-xs text-[#77736F]'>
                            {user?.role || 'Member'}
                        </p>
                    </div>
                </div>

                <div className='h-8 w-px bg-[#E5E3DF]' />

                <button
                    onClick={onLogout}
                    className="flex items-center gap-2 rounded-lg border border-[#E5E3DF] px-3 py-2 text-sm text-[#77736F] transition hover:border-[#E85028] hover:text-[#E85028]"
                >
                    <LogOut size={16} />
                    Logout
                </button>
            </div>
        </header>
    )
}