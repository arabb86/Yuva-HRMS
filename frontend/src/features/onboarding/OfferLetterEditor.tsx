/**
 * The offer letter HR writes (3 Dec 2026). HR types the whole letter; the system puts it on the YUVA letterhead.
 * {{name}}, {{role}}, {{joining_date}} and {{release_date}} are filled in for the candidate. The draft saves by itself.
 */
import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, Bold, Eye, Heading, List, Pilcrow, Plus, Save, Send, Table2, Trash2 } from 'lucide-react'

import * as onbApi from '@/api/onboarding'
import { ApiError } from '@/api/client'
import type { LetterBlock, LetterContent, OfferLetterView, OnboardingView } from '@/api/types'
import { Banner, Button, Dialog, Select, Spinner, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { cx } from '@/lib/cx'

type Block = LetterBlock & { key: number }

let nextKey = 1
const blank = (type: LetterBlock['type']): Block => ({
  key: nextKey++, type, text: '', items: type === 'bullets' ? [''] : [],
  rows: type === 'table' ? [['', ''], ['', '']] : [], header: true,
})
const withKeys = (c: LetterContent): Block[] => (c.blocks.length ? c.blocks.map((b) => ({ ...b, key: nextKey++ })) : [blank('paragraph')])

/** What is sent to the server: no editor keys, and no empty blocks. */
function toContent(blocks: Block[]): LetterContent {
  const kept = blocks
    .map(({ key: _key, ...b }): LetterBlock => (
      b.type === 'bullets' ? { ...b, items: b.items.filter((i) => i.trim()) } : b
    ))
    .filter((b) => {
      if (b.type === 'bullets') return b.items.length > 0
      if (b.type === 'table') return b.rows.some((r) => r.some((c) => c.trim()))
      return b.text.trim().length > 0
    })
  return { blocks: kept }
}

const errorText = (err: unknown) => (err instanceof ApiError ? (Object.values(err.details)[0] ?? err.message) : 'That didn’t work. Please try again.')

/** Puts text at the cursor of a field (or wraps the selected text), and tells React the value changed. */
function editField(el: HTMLInputElement | HTMLTextAreaElement, insert: string, wrap?: string) {
  const start = el.selectionStart ?? el.value.length
  const end = el.selectionEnd ?? start
  const chosen = el.value.slice(start, end)
  const piece = wrap ? `${wrap}${chosen || 'text'}${wrap}` : insert
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, 'value')?.set?.call(el, el.value.slice(0, start) + piece + el.value.slice(end))
  el.dispatchEvent(new Event('input', { bubbles: true }))
  el.focus()
  const at = start + piece.length
  el.setSelectionRange(at, at)
}

const fieldClass = 'w-full rounded-lg border border-line bg-surface px-3 py-2 text-[14px] text-ink outline-none focus:border-brand focus:ring-2 focus:ring-brand/20'

type Props = {
  onClose: () => void; employeeId: string; name: string; email: string | null; canRelease: boolean
  onReleased: (view: OnboardingView) => Promise<void> | void
}

/** Shown only while open: the saved draft is read fresh each time, then handed to the editor below. */
export function OfferLetterEditor(props: Props) {
  const letter = useQuery({ queryKey: ['offer-letter', props.employeeId], queryFn: () => onbApi.getOfferLetter(props.employeeId), gcTime: 0 })
  return (
    <Dialog open onClose={props.onClose} width="max-w-4xl" title={`Offer letter for ${props.name}`}
      description="Write the whole letter here. It is placed on the YUVA letterhead when you preview or release it.">
      {letter.data ? <EditorBody {...props} view={letter.data} /> : letter.isError
        ? <Banner kind="bad" title="Couldn’t open the editor">{errorText(letter.error)}</Banner>
        : <div className="grid place-items-center py-10"><Spinner /></div>}
    </Dialog>
  )
}

function EditorBody({ employeeId, name, email, canRelease, onReleased, view }: Props & { view: OfferLetterView }) {
  const toast = useToast()
  const qc = useQueryClient()
  const texts = useQuery({ queryKey: ['letter-texts'], queryFn: onbApi.listLetterTexts })

  const [blocks, setBlocks] = useState<Block[]>(() => withKeys(view.draft?.content ?? { blocks: [] }))
  const [basedOn, setBasedOn] = useState<string | null>(view.draft?.based_on_id ?? null)
  const [saved, setSaved] = useState<'saved' | 'saving' | 'failed' | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [pendingStart, setPendingStart] = useState<string | null>(null)
  const [naming, setNaming] = useState(false)
  const [textName, setTextName] = useState('')
  const lastField = useRef<HTMLInputElement | HTMLTextAreaElement | null>(null)
  const lastSaved = useRef(JSON.stringify(toContent(blocks)))

  // Autosave, a moment after HR stops typing. Work in progress isn't checked, so a half-finished letter saves fine.
  useEffect(() => {
    const content = toContent(blocks)
    const snapshot = JSON.stringify(content)
    if (snapshot === lastSaved.current) return
    const timer = setTimeout(async () => {
      setSaved('saving')
      try {
        await onbApi.saveOfferDraft(employeeId, content, basedOn)
        lastSaved.current = snapshot
        setSaved('saved')
      } catch { setSaved('failed') }
    }, 1500)
    return () => clearTimeout(timer)
  }, [blocks, basedOn, employeeId])

  const change = (key: number, edit: (b: Block) => Block) => setBlocks((all) => all.map((b) => (b.key === key ? edit(b) : b)))
  const move = (index: number, by: -1 | 1) => setBlocks((all) => {
    const to = index + by
    if (to < 0 || to >= all.length) return all
    const copy = [...all]
    ;[copy[index], copy[to]] = [copy[to], copy[index]]
    return copy
  })
  const remember = (ev: { currentTarget: HTMLInputElement | HTMLTextAreaElement }) => { lastField.current = ev.currentTarget }

  const empty = toContent(blocks).blocks.length === 0

  const startFrom = async (id: string) => {
    setPendingStart(null)
    if (id === '') { setBlocks([blank('paragraph')]); setBasedOn(null); return }
    try {
      const t = await onbApi.getLetterText(id)
      setBlocks(withKeys(t.content))
      setBasedOn(id)
    } catch (err) { setProblem(errorText(err)) }
  }
  const chooseStart = (id: string) => {
    setProblem(null)
    if (empty) void startFrom(id); else setPendingStart(id)
  }

  const preview = useMutation({
    mutationFn: () => onbApi.previewOffer(employeeId, name, toContent(blocks)),
    onMutate: () => setProblem(null),
    onError: (e) => setProblem(errorText(e)),
  })
  const saveText = useMutation({
    mutationFn: () => onbApi.saveLetterText(textName.trim(), toContent(blocks)),
    onSuccess: async (t) => {
      await qc.invalidateQueries({ queryKey: ['letter-texts'] })
      setBasedOn(t.id); setNaming(false); setTextName(''); toast('good', `Saved “${t.name}” as a starting text.`)
    },
    onError: (e) => setProblem(errorText(e)),
  })
  const release = useMutation({
    mutationFn: () => onbApi.releaseOffer(employeeId, toContent(blocks)),
    onSuccess: async (v) => { await onReleased(v); toast('good', `Offer letter emailed to ${name.split(' ')[0]}.`) },
    onError: (e) => { setConfirming(false); setProblem(errorText(e)) },
  })

  const missing = view.markers.filter((m) => !m.value)
  const insertMarker = (key: string) => { if (lastField.current) editField(lastField.current, `{{${key}}}`) }

  return (
    <>
      {(
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
            <Select label="Start from" value={basedOn ?? ''} onChange={(ev) => chooseStart(ev.target.value)}>
              <option value="">Blank</option>
              {texts.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
            <p className="text-[13px] text-ink-3" role="status">
              {saved === 'saving' && 'Saving the draft…'}{saved === 'saved' && 'Draft saved'}
              {saved === 'failed' && 'Couldn’t save the draft. Your changes are still here.'}
            </p>
          </div>
          {pendingStart !== null && (
            <Banner kind="attention" title="Replace what you’ve written?">
              <p>Starting from {pendingStart === '' ? 'a blank letter' : 'the saved text'} removes what is in the editor now.</p>
              <div className="mt-2 flex gap-2">
                <Button size="sm" onClick={() => void startFrom(pendingStart)}>Replace</Button>
                <Button size="sm" variant="secondary" onClick={() => setPendingStart(null)}>Keep mine</Button>
              </div>
            </Banner>
          )}

          <div className="flex flex-wrap items-center gap-2 rounded-xl bg-surface-2 p-2.5" aria-label="Fill-in markers">
            <span className="px-1 text-[13px] font-semibold text-ink-2">Fill in for {name.split(' ')[0]}:</span>
            {view.markers.map((m) => (
              <button key={m.key} type="button" onMouseDown={(ev) => ev.preventDefault()} onClick={() => insertMarker(m.key)}
                title={m.value ? `Will print: ${m.value}` : 'Not set yet'}
                className={cx('rounded-full border px-2.5 py-1 text-[13px] font-medium hover:bg-surface', m.value ? 'border-line text-ink' : 'border-attention text-attention')}>
                {m.label}{m.value ? '' : ' (not set)'}
              </button>
            ))}
            <Button size="sm" variant="secondary" onMouseDown={(ev) => ev.preventDefault()}
              onClick={() => { if (lastField.current) editField(lastField.current, '', '**') }}><Bold aria-hidden className="size-4" /> Bold</Button>
          </div>
          {missing.length > 0 && (
            <p className="text-[13px] text-attention">
              {missing.map((m) => m.label).join(', ')} {missing.length === 1 ? 'isn’t' : 'aren’t'} set for {name.split(' ')[0]} yet, so the letter can’t use {missing.length === 1 ? 'it' : 'them'} until it is.
            </p>
          )}

          <div className="flex max-h-[52vh] flex-col gap-3 overflow-y-auto pr-1">
            {blocks.map((b, i) => (
              <div key={b.key} className="rounded-xl border border-line p-3">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <span className="text-[12.5px] font-semibold tracking-wide text-ink-3 uppercase">
                    {{ heading: 'Heading', paragraph: 'Paragraph', bullets: 'Bullet list', table: 'Table' }[b.type]}
                  </span>
                  <div className="flex gap-1">
                    <Button size="icon" variant="ghost" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp aria-hidden className="size-4" /></Button>
                    <Button size="icon" variant="ghost" aria-label="Move down" disabled={i === blocks.length - 1} onClick={() => move(i, 1)}><ArrowDown aria-hidden className="size-4" /></Button>
                    <Button size="icon" variant="ghost" aria-label="Remove this block"
                      onClick={() => setBlocks((all) => (all.length > 1 ? all.filter((x) => x.key !== b.key) : [blank('paragraph')]))}><Trash2 aria-hidden className="size-4" /></Button>
                  </div>
                </div>
                {(b.type === 'heading' || b.type === 'paragraph') && (
                  <textarea className={fieldClass} rows={b.type === 'heading' ? 1 : 4} value={b.text} onFocus={remember}
                    aria-label={b.type === 'heading' ? 'Heading text' : 'Paragraph text'}
                    onChange={(ev) => change(b.key, (x) => ({ ...x, text: ev.target.value }))} />
                )}
                {b.type === 'bullets' && (
                  <textarea className={fieldClass} rows={Math.max(3, b.items.length + 1)} value={b.items.join('\n')} onFocus={remember}
                    aria-label="Bullet points, one per line"
                    onChange={(ev) => change(b.key, (x) => ({ ...x, items: ev.target.value.split('\n') }))} />
                )}
                {b.type === 'bullets' && <p className="mt-1 text-[12.5px] text-ink-3">One bullet per line.</p>}
                {b.type === 'table' && <TableEditor block={b} onFocus={remember} onChange={(edit) => change(b.key, edit)} />}
              </div>
            ))}
          </div>

          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" onClick={() => setBlocks((a) => [...a, blank('heading')])}><Heading aria-hidden className="size-4" /> Heading</Button>
            <Button size="sm" variant="secondary" onClick={() => setBlocks((a) => [...a, blank('paragraph')])}><Pilcrow aria-hidden className="size-4" /> Paragraph</Button>
            <Button size="sm" variant="secondary" onClick={() => setBlocks((a) => [...a, blank('bullets')])}><List aria-hidden className="size-4" /> Bullets</Button>
            <Button size="sm" variant="secondary" onClick={() => setBlocks((a) => [...a, blank('table')])}><Table2 aria-hidden className="size-4" /> Table</Button>
          </div>

          {problem && <Banner kind="bad" title="This can’t go yet">{problem}</Banner>}

          {naming && (
            <form className="flex flex-col gap-3 rounded-xl bg-surface-2 p-3 sm:flex-row sm:items-end"
              onSubmit={(ev) => { ev.preventDefault(); if (textName.trim().length >= 3) saveText.mutate() }}>
              <div className="flex-1"><TextField label="Name for this starting text" value={textName} onChange={(ev) => setTextName(ev.target.value)} autoFocus placeholder="e.g. Standard offer letter" /></div>
              <Button type="submit" busy={saveText.isPending} disabled={textName.trim().length < 3}>Save</Button>
              <Button type="button" variant="secondary" onClick={() => setNaming(false)}>Cancel</Button>
            </form>
          )}

          {confirming ? (
            <Banner kind="attention" title={`Email this letter to ${name}?`}>
              <p>It goes to {email ?? 'their personal email'} as a PDF and is saved in the employee’s folder. Their details stay locked until you approve the signed copy.</p>
              <div className="mt-2 flex gap-2">
                <Button busy={release.isPending} onClick={() => release.mutate()}><Send aria-hidden className="size-4" /> Release and email</Button>
                <Button variant="secondary" onClick={() => setConfirming(false)}>Back</Button>
              </div>
            </Banner>
          ) : (
            <div className="flex flex-wrap justify-between gap-2 border-t border-line pt-4">
              <Button variant="secondary" disabled={empty || naming} onClick={() => { setNaming(true); setProblem(null) }}><Save aria-hidden className="size-4" /> Save as starting text</Button>
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" busy={preview.isPending} disabled={empty} onClick={() => preview.mutate()}><Eye aria-hidden className="size-4" /> Preview</Button>
                <Button disabled={empty || !canRelease} onClick={() => { setProblem(null); setConfirming(true) }}><Send aria-hidden className="size-4" /> Release offer letter</Button>
              </div>
            </div>
          )}
          {!canRelease && <p className="text-[13px] text-ink-3"><Plus aria-hidden className="mr-1 inline size-3.5 rotate-45" />The letter can’t be released yet. See the notes on the onboarding page.</p>}
        </div>
      )}
    </>
  )
}

function TableEditor({ block, onChange, onFocus }: {
  block: Block; onChange: (edit: (b: Block) => Block) => void
  onFocus: (ev: { currentTarget: HTMLInputElement }) => void
}) {
  const cols = block.rows[0]?.length ?? 0
  const setCell = (r: number, c: number, v: string) => onChange((b) => ({ ...b, rows: b.rows.map((row, ri) => (ri === r ? row.map((cell, ci) => (ci === c ? v : cell)) : row)) }))
  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-1">
          <tbody>
            {block.rows.map((row, r) => (
              <tr key={r}>
                {row.map((cell, c) => (
                  <td key={c}>
                    <input className={cx(fieldClass, block.header && r === 0 && 'font-semibold')} value={cell} onFocus={onFocus}
                      aria-label={`Row ${r + 1}, column ${c + 1}`} onChange={(ev) => setCell(r, c, ev.target.value)} />
                  </td>
                ))}
                <td className="w-9">
                  <Button size="icon" variant="ghost" aria-label={`Remove row ${r + 1}`} disabled={block.rows.length <= 1}
                    onClick={() => onChange((b) => ({ ...b, rows: b.rows.filter((_, ri) => ri !== r) }))}><Trash2 aria-hidden className="size-4" /></Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="secondary" onClick={() => onChange((b) => ({ ...b, rows: [...b.rows, Array<string>(cols || 2).fill('')] }))}>Add row</Button>
        <Button size="sm" variant="secondary" disabled={cols >= 8} onClick={() => onChange((b) => ({ ...b, rows: b.rows.map((r) => [...r, '']) }))}>Add column</Button>
        <Button size="sm" variant="secondary" disabled={cols <= 1} onClick={() => onChange((b) => ({ ...b, rows: b.rows.map((r) => r.slice(0, -1)) }))}>Remove last column</Button>
        <label className="ml-auto flex items-center gap-2 text-[13.5px] text-ink-2">
          <input type="checkbox" checked={block.header} onChange={(ev) => onChange((b) => ({ ...b, header: ev.target.checked }))} /> First row is a heading
        </label>
      </div>
    </div>
  )
}
