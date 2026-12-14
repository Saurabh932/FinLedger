
import api, { refreshSessionRequest } from '../lib/api'

export const registerUser = async (userData) => {
    const response = await api.post('/auth/register', userData)
    return response.data
}

export const loginUser = async (credentials) => {
    const response = await api.post('/auth/login', credentials)
    return response.data
}

export const refreshSession = refreshSessionRequest

export const logoutUser = async () => {
    const response = await api.post(
        '/auth/logout',
        {},
        { skipAuthRefresh: true },
    )

    return response.data
}
