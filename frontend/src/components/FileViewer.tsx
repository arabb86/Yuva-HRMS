import { useEffect, useState } from 'react'
import { Download, FileWarning, X } from 'lucide-react'

import { downloadFile, fetchFile } from '@/api/client'
import { Button, Dialog, Skeleton } from '@/components/ui'

/** canDownload false: an employee's document opened by HR, who views but never downloads (15 Dec 2026). */
export type ViewedFile = { title: string; path: string; filename: string; canDownload?: boolean }

/**
 * Shows a document inside the page, so HR can read it without downloading it (19 Nov 2026).
 * PDFs use the browser's own PDF viewer; images are shown as they are. Download stays one click away.
 */
export function FileViewer({ file, onClose }: { file: ViewedFile | null; onClose: () => void }) {
  const [state, setState] = useState<{ url: string; type: string } | 'loading' | 'error'>('loading')

  useEffect(() => {
    if (!file) return
    let url = ''
    let live = true
    setState('loading')
    fetchFile(file.path)
      .then((blob) => {
        url = URL.createObjectURL(blob)
        if (live) setState({ url, type: blob.type })
      })
      .catch(() => { if (live) setState('error') })
    return () => { live = false; if (url) URL.revokeObjectURL(url) }
  }, [file])

  const isPdf = typeof state === 'object' && (state.type === 'application/pdf' || file?.filename.toLowerCase().endsWith('.pdf'))
  const isImage = typeof state === 'object' && state.type.startsWith('image/')

  return (
    <Dialog open={!!file} onClose={onClose} title={file?.title ?? ''} width="max-w-5xl">
      {file && (
        <div className="flex flex-col gap-3">
          <div className="-mt-3 flex items-center justify-between gap-3">
            <p className="truncate text-[13.5px] text-ink-3">{file.filename}</p>
            <div className="flex flex-none gap-2">
              {file.canDownload !== false && (
                <Button size="sm" variant="secondary" onClick={() => downloadFile(file.path, file.filename).catch(() => {})}>
                  <Download aria-hidden className="size-3.5" /> Download
                </Button>
              )}
              <Button size="sm" variant="secondary" onClick={onClose} aria-label="Close"><X aria-hidden className="size-3.5" /></Button>
            </div>
          </div>
          <div className="h-[72vh] overflow-hidden rounded-xl border border-line bg-surface-2">
            {state === 'loading' && <Skeleton className="size-full" />}
            {state === 'error' && (
              <p className="flex h-full flex-col items-center justify-center gap-2 text-ink-2">
                <FileWarning aria-hidden className="size-6 text-ink-3" /> Couldn’t open this file. Try again in a moment.
              </p>
            )}
            {isPdf && <iframe title={file.title} src={(state as { url: string }).url} className="size-full" />}
            {isImage && <img src={(state as { url: string }).url} alt={file.title} className="size-full object-contain" />}
            {typeof state === 'object' && !isPdf && !isImage && (
              <p className="flex h-full items-center justify-center text-ink-2">This file type can’t be shown here.</p>
            )}
          </div>
        </div>
      )}
    </Dialog>
  )
}
