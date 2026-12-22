import { NextResponse, type NextRequest } from 'next/server'

const SESSION_COOKIE = 'relay_session'
const AUTH_PATHS = ['/login', '/signup']

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl
  const hasSession = request.cookies.has(SESSION_COOKIE)
  const isAuthPath = AUTH_PATHS.some(
    (path) => pathname === path || pathname.startsWith(`${path}/`),
  )
  // Landing page (/) and documentation (/docs/*) are public in both states;
  // the root page itself decides landing vs. dashboard from the session.
  const isPublic =
    isAuthPath || pathname === '/' || pathname === '/docs' || pathname.startsWith('/docs/')

  if (!hasSession && !isPublic) {
    const url = request.nextUrl.clone()
    url.pathname = '/login'
    url.search = ''
    url.searchParams.set('next', pathname)
    return NextResponse.redirect(url)
  }

  if (hasSession && isAuthPath) {
    const url = request.nextUrl.clone()
    url.pathname = '/'
    url.search = ''
    return NextResponse.redirect(url)
  }

  return NextResponse.next()
}

export const config = {
  matcher: ['/((?!_next/static|_next/image|icon.svg|favicon.ico).*)'],
}
