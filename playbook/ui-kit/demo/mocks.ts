// Mock backend for the demo + e2e (MSW): same contracts as go/places,
// go/guard TokenHandler, go/validate BankHandler and FieldErrors.Write.
import { HttpResponse, http } from 'msw'
import { setupWorker } from 'msw/browser'

const berlin = {
  label: 'Karl-Liebknecht-Str. 8, 10178 Berlin, Germany',
  street: 'Karl-Liebknecht-Straße',
  housenumber: '8',
  postcode: '10178',
  city: 'Berlin',
  country: 'Germany',
  countrycode: 'DE',
  lat: 52.52,
  lon: 13.41,
}
const lekki = {
  label: '12 Admiralty Way, Lekki Phase 1, Lagos, Nigeria',
  street: 'Admiralty Way',
  housenumber: '12',
  city: 'Lagos',
  district: 'Lekki Phase 1',
  country: 'Nigeria',
  countrycode: 'NG',
  lat: 6.44,
  lon: 3.47,
}

export const handlers = [
  http.get('/api/places/autocomplete', ({ request }) => {
    const q = new URL(request.url).searchParams.get('q')?.toLowerCase() ?? ''
    const all = [
      { id: 'P-BER', main: 'Karl-Liebknecht-Str. 8', secondary: 'Berlin, Germany', source: 'google' },
      { id: 'P-LOS', main: '12 Admiralty Way', secondary: 'Lekki Phase 1, Lagos, Nigeria', source: 'google' },
    ]
    return HttpResponse.json({ suggestions: all.filter((s) => `${s.main} ${s.secondary}`.toLowerCase().includes(q)) })
  }),
  http.get('/api/places/details', ({ request }) =>
    HttpResponse.json(new URL(request.url).searchParams.get('id') === 'P-LOS' ? lekki : berlin),
  ),
  http.get('/api/places/reverse', () => HttpResponse.json(berlin)),
  http.get('/api/form-token', () => HttpResponse.json({ token: 'demo-token' })),
  http.get('/api/iban/bank', () => HttpResponse.json({ name: 'Commerzbank', bic: 'COBADEFFXXX' })),
  http.post('/api/signup', async ({ request }) => {
    const body = (await request.json()) as Record<string, string>
    if (!request.headers.get('Idempotency-Key')) return HttpResponse.json({ error: 'missing Idempotency-Key' }, { status: 400 })
    if (body.website) return HttpResponse.json({ error: 'submission rejected' }, { status: 400 })
    if (body.email === 'taken@example.com')
      return HttpResponse.json(
        { error: 'Check the highlighted fields', fields: { email: 'That email already has an account — sign in instead' } },
        { status: 400 },
      )
    return HttpResponse.json({ id: 'u_1' }, { status: 201 })
  }),
]

export const worker = setupWorker(...handlers)
