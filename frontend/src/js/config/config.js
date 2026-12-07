const CONFIG_API = {
    HTTP_URL: import.meta.env.VITE_API_BASE_URL || window.location.origin,
    VAD_URL: import.meta.env.VITE_VAD_BASE_URL || (import.meta.env.PROD ? '/vad/' : 'http://127.0.0.1:5173/vad/')
}

export default CONFIG_API
