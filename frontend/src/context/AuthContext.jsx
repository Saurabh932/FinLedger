import { useState } from 'react'

import { loginUser } from '../services/auth.service'
import { setAccessToken } from '../lib/api'
import AuthContext from './auth-context'

export function AuthProvider({ children }) {
    const [user, setUser] = useState(null)

    const login = async (credentials) => {
        const data = await loginUser(credentials)

        setAccessToken(data.access_token)
        setUser(data.user)

        return data.user
    }

    const logout = () => {
        setAccessToken(null)
        setUser(null)
    }

    const value = {
        user,
        isAuthenticated: Boolean(user),
        login,
        logout,
    }

    return (
        <AuthContext.Provider value={value}>
            {children}
        </AuthContext.Provider>
    )
}