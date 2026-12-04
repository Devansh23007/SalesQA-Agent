// @vitest-environment jsdom
import React from 'react'
import { createRoot } from 'react-dom/client'
import { act } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { AnalyticsView } from './AnalyticsView'
import { CallAuditsView } from './CallAuditsView'

;(globalThis as any).IS_REACT_ACT_ENVIRONMENT = true

describe('Frontend core views', () => {
  it('renders CallAuditsView queue items and draft review action', () => {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const onOpenCallId = vi.fn()

    act(() => {
      createRoot(container).render(
        <CallAuditsView
          audits={[{
            audit_id: 'aud-12345678',
            call_id: 'call-12345678',
            source_type: 'transcript',
            status: 'draft',
            provider: 'groq',
            scorecard_version: 2,
            coverage_percent: 75,
            overall_score: 88,
            outdated: false,
            created_at: '2026-12-04T00:00:00Z',
          }]}
          busy={false}
          statusFilter=""
          setStatusFilter={() => {}}
          onRefresh={() => {}}
          onOpenCallId={onOpenCallId}
        />
      )
    })

    expect(container.textContent).toContain('Audit review queue')
    expect(container.textContent).toContain('75%')
    expect(container.textContent).toContain('88%')
    const button = Array.from(container.querySelectorAll('button')).find(b => b.textContent === 'Review draft')
    expect(button).toBeDefined()
    act(() => { button!.click() })
    expect(onOpenCallId).toHaveBeenCalledWith('call-12345678')
  })

  it('marks provider=none audits explicitly as not scored in CallAuditsView', () => {
    const container = document.createElement('div')
    document.body.appendChild(container)

    act(() => {
      createRoot(container).render(
        <CallAuditsView
          audits={[{
            audit_id: 'aud-00000001',
            call_id: 'call-00000001',
            source_type: 'transcript',
            status: 'draft',
            provider: 'none',
            scorecard_version: 1,
            coverage_percent: 0,
            overall_score: null,
            outdated: false,
            created_at: '2026-12-04T00:00:00Z',
          }]}
          busy={false}
          statusFilter=""
          setStatusFilter={() => {}}
          onRefresh={() => {}}
          onOpenCallId={() => {}}
        />
      )
    })

    expect(container.textContent).toContain('not scored (no LLM)')
  })

  it('renders AnalyticsView KPIs, trends, and export controls', () => {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const onExport = vi.fn()

    act(() => {
      createRoot(container).render(
        <AnalyticsView
          busy={false}
          filterStart=""
          filterEnd=""
          filterLabel=""
          filterScorecard=""
          setFilterStart={() => {}}
          setFilterEnd={() => {}}
          setFilterLabel={() => {}}
          setFilterScorecard={() => {}}
          scorecards={[]}
          metrics={{ calls_received: 5, calls_processed: 4, audits_awaiting_review: 1, average_approved_score: 91.5, approved_audits: 3 }}
          analyticsData={{
            trends: [{ period_start: '2026-11-30', approved_audits: 3, average_approved_score: 91.5 }],
            compliance: { total_flags: 1, by_status: { potential: 1 }, by_severity: { high: 1 } },
            criteria: [{ scorecard_id: 'sc1', scorecard_version: 1, criterion_id: 'opening', name: 'Opening', assessed_count: 3, average_percent: 90 }],
          }}
          onRefresh={() => {}}
          onExport={onExport}
        />
      )
    })

    expect(container.textContent).toContain('91.5%')
    expect(container.textContent).toContain('Opening')
    const pdfBtn = Array.from(container.querySelectorAll('button')).find(b => b.textContent === 'Export PDF')
    expect(pdfBtn).toBeDefined()
    act(() => { pdfBtn!.click() })
    expect(onExport).toHaveBeenCalledWith('pdf')
  })
})
