import axios from 'axios'

// In-memory access token. Intentionally not persisted in localStorage
let accessToken = null

export const setAccessToken = (token) => {
    accessToken = token
}


const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL,
    headers: {
        'Content-Type': 'application/json',
    },
    timeout: 10000,
})

// An interceptor allows us to execute logic before a request is sent or after a response is received.
// Attach the token to authenticated requests
api.interceptors.request.use((config) => {
    if (accessToken) {
        // Axios automatically attaches the token whenever one is available
        config.headers.Authorization = `Bearer ${accessToken}`
    }

    return config
})

export default api