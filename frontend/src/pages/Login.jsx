
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { zodResolver } from '@hookform/resolvers/zod'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Wallet, LoaderCircle } from 'lucide-react'

import { useAuth } from '../context/useAuth'

const loginSchema = z.object({
  email: z.string().trim().email('Enter a valid email address'),
  password: z.string().min(1, 'Password is required'),
})

const inputClass =
  'w-full rounded-lg border border-[#E5E3DF] bg-white px-4 py-3 text-sm text-[#252525] placeholder:text-[#A09B95] outline-none transition focus:border-[#E85028] focus:ring-2 focus:ring-[#E85028]/10'

export default function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const [serverError, setServerError] = useState('')

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: '',
      password: '',
    },
  })

  const onSubmit = async (formData) => {
    setServerError('')

    try {
      await login(formData)

      const destination = location.state?.from?.pathname || '/dashboard'
      navigate(destination, { replace: true })
    } catch (error) {
      setServerError(
        error.response?.data?.detail ||
        'Unable to sign in. Please try again.'
      )
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#F4F4F2] px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-[#E85028] text-white shadow-[var(--shadow-card)]">
            <Wallet size={27} />
          </div>

          <h1 className="text-3xl font-semibold tracking-tight text-[#252525]">
            FinLedger
          </h1>

          <p className="mt-2 text-sm text-[#77736F]">
            Your financial management platform
          </p>
        </div>

        <section className="rounded-2xl border border-[#E5E3DF] bg-white p-7 shadow-[var(--shadow-card)] sm:p-8">
          <h2 className="text-xl font-semibold text-[#252525]">
            Welcome back
          </h2>

          <p className="mb-6 mt-1 text-sm text-[#77736F]">
            Sign in to access your account.
          </p>

          {serverError && (
            <div
              role="alert"
              className="mb-5 rounded-lg border border-[#B94B45]/20 bg-[#F9ECEA] p-3 text-sm text-[#B94B45]"
            >
              {serverError}
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
            <div>
              <label
                htmlFor="email"
                className="mb-2 block text-sm font-medium text-[#252525]"
              >
                Email address
              </label>

              <input
                id="email"
                type="email"
                autoComplete="email"
                placeholder="your_email@example.com"
                {...register('email')}
                className={inputClass}
              />

              {errors.email && (
                <p className="mt-1 text-xs text-[#B94B45]">
                  {errors.email.message}
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="password"
                className="mb-2 block text-sm font-medium text-[#252525]"
              >
                Password
              </label>

              <input
                id="password"
                type="password"
                autoComplete="current-password"
                placeholder="Enter your password"
                {...register('password')}
                className={inputClass}
              />

              {errors.password && (
                <p className="mt-1 text-xs text-[#B94B45]">
                  {errors.password.message}
                </p>
              )}
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-[#E85028] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#914722] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting && (
                <LoaderCircle size={18} className="animate-spin" />
              )}
              {isSubmitting ? 'Signing in...' : 'Sign in'}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-[#77736F]">
            Don't have an account?{' '}
            <Link
              to="/register"
              className="font-semibold text-[#E85028] hover:text-[#914722]"
            >
              Create an account
            </Link>
          </p>
        </section>

        <p className="mt-6 text-center text-xs text-[#A09B95]">
          FinLedger · Secure financial management
        </p>
      </div>
    </main>
  )
}
