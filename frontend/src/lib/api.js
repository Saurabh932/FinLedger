
import axios from 'axios'

let accessToken = null
let refreshPromise = null

export const setAccessToken = (token) => {
    accessToken = token
}

const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL,
    headers: {
        'Content-Type': 'application/json',
    },
    timeout: 10000,
    withCredentials: true,
})

const getCookie = (name) => {
    const cookie = document.cookie
        .split('; ')
        .find((item) => item.startsWith(`${name}=`))

    return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : null
}

const getCsrfToken = () => getCookie('finledger_csrf')

export const refreshSessionRequest = async () => {
    if (!refreshPromise) {
        refreshPromise = api
            .post(
                '/auth/refresh',
                {},
                { skipAuthRefresh: true },
            )
            .then((response) => {
                setAccessToken(response.data.access_token)
                return response.data
            })
            .finally(() => {
                refreshPromise = null
            })
    }

    return refreshPromise
}

api.interceptors.request.use((config) => {
    if (accessToken) {
        config.headers.Authorization = `Bearer ${accessToken}`
    }

    const url = config.url || ''
    const requiresCsrf =
        url.endsWith('/auth/refresh') || url.endsWith('/auth/logout')

    if (requiresCsrf) {
        const csrfToken = getCsrfToken()

        if (csrfToken) {
            config.headers['X-CSRF-Token'] = csrfToken
        }
    }

    return config
})

api.interceptors.response.use(
    (response) => response,
    async (error) => {
        const originalRequest = error.config

        if (
            error.response?.status !== 401 ||
            !originalRequest ||
            originalRequest._retry ||
            originalRequest.skipAuthRefresh
        ) {
            return Promise.reject(error)
        }

        const url = originalRequest.url || ''

        if (
            url.includes('/auth/login') ||
            url.includes('/auth/register') ||
            url.includes('/auth/refresh') ||
            url.includes('/auth/logout')
        ) {
            return Promise.reject(error)
        }

        originalRequest._retry = true

        try {
            const data = await refreshSessionRequest()
            const newToken = data.access_token

            originalRequest.headers = originalRequest.headers || {}
            originalRequest.headers.Authorization = `Bearer ${newToken}`

            return api(originalRequest)
        } catch (refreshError) {
            setAccessToken(null)
            window.dispatchEvent(new Event('auth:session-expired'))

            return Promise.reject(refreshError)
        }
    },
)

export default api
