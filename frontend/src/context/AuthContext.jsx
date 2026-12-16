
import { useCallback, useEffect, useState } from 'react'

import { setAccessToken } from '../lib/api'
import {
    loginUser,
    logoutUser,
    refreshSession,
} from '../services/auth.service'
import { preloadLocalAssistantModel } from '../services/assistant-model'
import AuthContext from './auth-context'

export function AuthProvider({ children }) {
    const [user, setUser] = useState(null)
    const [isLoading, setIsLoading] = useState(true)

    useEffect(() => {
        let mounted = true

        const initializeAuth = async () => {
            try {
                const data = await refreshSession()

                if (mounted) {
                    setAccessToken(data.access_token)
                    setUser(data.user)
                }
            } catch {
                setAccessToken(null)

                if (mounted) {
                    setUser(null)
                }
            } finally {
                if (mounted) {
                    setIsLoading(false)
                }
            }
        }

        initializeAuth()

        return () => {
            mounted = false
        }
    }, [])

    useEffect(() => {
        const handleSessionExpired = () => {
            setAccessToken(null)
            setUser(null)
        }

        window.addEventListener(
            'auth:session-expired',
            handleSessionExpired,
        )

        return () => {
            window.removeEventListener(
                'auth:session-expired',
                handleSessionExpired,
            )
        }
    }, [])

    useEffect(() => {
        if (user) {
            // Start the one-time browser download after authentication so it is
            // usually ready before the user opens the Assistant page.
            preloadLocalAssistantModel().catch(() => {})
        }
    }, [user])

    const login = useCallback(async (credentials) => {
        const data = await loginUser(credentials)

        setAccessToken(data.access_token)
        setUser(data.user)

        return data.user
    }, [])

    const logout = useCallback(async () => {
        try {
            await logoutUser()
        } finally {
            setAccessToken(null)
            setUser(null)
        }
    }, [])

    const value = {
        user,
        isAuthenticated: Boolean(user),
        isLoading,
        login,
        logout,
    }

    return (
        <AuthContext.Provider value={value}>
            {children}
        </AuthContext.Provider>
    )
}
