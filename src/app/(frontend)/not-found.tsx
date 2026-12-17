import Link from 'next/link'

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col items-center justify-center bg-paper px-6 py-16 text-center text-ink">
      <div className="w-full rounded-[24px] border border-line bg-white p-8 shadow-[0_2px_0_#eae5fa]">
        <p className="text-sm font-extrabold tracking-wide text-grape-dark">404</p>
        <h1 className="mt-2 font-display text-4xl font-extrabold tracking-tight">
          Page not found
        </h1>
        <p className="mt-3 text-base text-quiet">
          The page you’re looking for doesn’t exist or has been moved.
        </p>
        <Link
          className="mt-6 inline-flex min-h-11 items-center rounded-xl bg-grape px-5 text-sm font-extrabold text-white hover:bg-grape-dark"
          href="/"
        >
          &larr; Back to School Post
        </Link>
      </div>
    </main>
  )
}
