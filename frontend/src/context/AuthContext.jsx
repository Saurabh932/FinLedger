import { createContext, useContext, useState } from 'react'

import { loginUser } from '../services/auth.service'
import { setAccessToken } from '../lib/api'

const AuthContext = createContext(null)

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
        user, isAuthenticated: Boolean(user), login, logout
    }

    return (
        <AuthContext.Provider value={value}>
            {children}
        </AuthContext.Provider>
    )
}

export function useAuth() {
    const context = useContext(AuthContext)

    if (!context) {
        throw new Error(
            "useAuth must be used inside AuthProvider"
        )
    }
    return context
}