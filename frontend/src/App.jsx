import { useEffect, useRef, useState } from 'react'
import {
  Scissors, Youtube, Upload, FileVideo, Download, CheckCircle2,
  AlertCircle, LoaderCircle, Sparkles, FolderArchive, Play, Clock3, Hash, Captions
} from 'lucide-react'

const API = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

const SIZES = [
  { id: 'original', name: 'Original', note: 'Keep source size' },
  { id: 'short', name: 'Short form', note: '1080×1920 · 9:16', ratio: '9/16' },
  { id: 'long', name: 'Long form', note: '1920×1080 · 16:9', ratio: '16/9' },
  { id: 'square', name: 'Square', note: '1080×1080 · 1:1', ratio: '1/1' },
  { id: 'custom', name: 'Custom', note: 'Set your own size' },
]

const SUB_STYLES = [
  { id: 'pop', name: 'Pop', note: 'Active word flashes yellow' },
  { id: 'neon', name: 'Neon', note: 'Cyan glow, pink word' },
  { id: 'karaoke', name: 'Karaoke', note: 'Colour sweeps across' },
  { id: 'boxed', name: 'Boxed', note: 'Words on a dark bar' },
  { id: 'minimal', name: 'Minimal', note: 'Clean and quiet' },
  { id: 'mix', name: 'Mix', note: 'A different style per part' },
]

const LENGTHS = [30, 50, 60, 90, 120]

export default function App() {
  const [mode, setMode] = useState('youtube')
  const [url, setUrl] = useState('')
  const [file, setFile] = useState(null)
  const [startTime, setStartTime] = useState('')
  const [endTime, setEndTime] = useState('')
  const [duration, setDuration] = useState(50)
  const [position, setPosition] = useState('top')
  const [firstPart, setFirstPart] = useState(1)
  const [size, setSize] = useState('original')
  const [width, setWidth] = useState(1080)
  const [height, setHeight] = useState(1920)
  const [fit, setFit] = useState('blur')
  const [subtitles, setSubtitles] = useState(false)
  const [subStyle, setSubStyle] = useState('pop')
  const [subLang, setSubLang] = useState('auto')
  const [job, setJob] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const fileRef = useRef(null)

  useEffect(() => {
    if (!job?.job_id || ['completed', 'failed'].includes(job.status)) return
    const timer = setInterval(async () => {
      try {
        const response = await fetch(`${API}/api/jobs/${job.job_id}`)
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Could not check job status.')
        setJob(data)
      } catch (e) {
        setError(e.message)
      }
    }, 1500)
    return () => clearInterval(timer)
  }, [job?.job_id, job?.status])

  async function generate(e) {
    e.preventDefault()
    setError('')
    setJob(null)
    if (mode === 'youtube' && !url.trim()) return setError('Paste a YouTube URL first.')
    if (mode === 'upload' && !file) return setError('Choose a video file first.')
    const first = Number(firstPart)
    if (!Number.isInteger(first) || first < 1 || first > 9999) return setError('First part number must be a whole number from 1 to 9999.')
    if (size === 'custom' && (width < 240 || width > 4096 || height < 240 || height > 4096))
      return setError('Custom width and height must be between 240 and 4096 pixels.')

    const form = new FormData()
    form.append('clip_seconds', String(duration))
    form.append('position', position)
    form.append('start_time', startTime.trim())
    form.append('end_time', endTime.trim())
    form.append('first_part', String(first))
    form.append('size', size)
    form.append('width', String(width))
    form.append('height', String(height))
    form.append('fit', fit)
    form.append('subtitles', String(subtitles))
    form.append('sub_style', subStyle)
    form.append('sub_lang', subLang)
    let endpoint = `${API}/api/jobs/youtube`
    if (mode === 'youtube') form.append('url', url.trim())
    else {
      endpoint = `${API}/api/jobs/upload`
      form.append('file', file)
    }

    setBusy(true)
    try {
      const response = await fetch(endpoint, { method: 'POST', body: form })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check your settings and try again.')
      setJob({ job_id: data.job_id, status: 'queued', progress: 0, message: 'Starting your job...', clips: [] })
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const running = job && !['completed', 'failed'].includes(job.status)
  const completed = job?.status === 'completed'
  const first = Math.max(1, Number(firstPart) || 1)
  const ratioOf = s => s.id === 'custom' ? `${width || 9}/${height || 16}` : s.ratio || '4/3'

  return (
    <main className="shell">
      <header className="topbar">
        <a className="brand" href="#"><span className="brand-icon"><Scissors size={19}/></span> AutoClip<span>Studio</span></a>
        <div className="local-pill"><span/> LOCAL WORKSPACE</div>
      </header>

      <section className="hero">
        <div className="eyebrow"><Sparkles size={14}/> LONG VIDEO, SHORTER CONTENT</div>
        <h1>Every moment.<br/><em>One click away.</em></h1>
        <p className="hero-copy">Pick a stretch of any video, cut it into numbered parts, reframe it for shorts or widescreen, and caption every part in its own style.</p>
      </section>

      <section className="workspace">
        <div className="panel-heading">
          <div><div className="step-label">01 / SOURCE</div><h2>Bring your video</h2></div>
          <span className="secure-note"><span/> Processed on your machine</span>
        </div>

        <div className="tabs">
          <button className={mode === 'youtube' ? 'tab active' : 'tab'} onClick={() => setMode('youtube')} type="button"><Youtube size={17}/> YouTube link</button>
          <button className={mode === 'upload' ? 'tab active' : 'tab'} onClick={() => setMode('upload')} type="button"><Upload size={17}/> Upload video</button>
        </div>

        <form onSubmit={generate}>
          {mode === 'youtube' ? (
            <label className="field-label">VIDEO URL
              <div className="url-input"><Youtube size={19}/><input value={url} onChange={e => setUrl(e.target.value)} placeholder="Paste a YouTube video link..." /></div>
              <small>Use a video you own or have permission to download and edit.</small>
            </label>
          ) : (
            <div className="field-label">VIDEO FILE
              <button className="dropzone" type="button" onClick={() => fileRef.current?.click()}>
                <input ref={fileRef} type="file" accept="video/mp4,video/quicktime,video/x-matroska,video/webm,video/x-msvideo,.m4v" hidden onChange={e => setFile(e.target.files?.[0] || null)} />
                <span className="upload-icon"><FileVideo size={23}/></span>
                <strong>{file ? file.name : 'Choose a video to upload'}</strong>
                <small>{file ? `${(file.size / (1024 * 1024)).toFixed(1)} MB` : 'MP4, MOV, MKV, WEBM, AVI or M4V'}</small>
              </button>
            </div>
          )}

          <div className="step-label settings-label">02 / CLIP RANGE</div>
          <div className="settings-grid">
            <label className="field-label">START AT
              <div className="url-input"><Clock3 size={17}/><input value={startTime} onChange={e => setStartTime(e.target.value)} placeholder="0:00" inputMode="text" /></div>
            </label>
            <label className="field-label">END AT
              <div className="url-input"><Clock3 size={17}/><input value={endTime} onChange={e => setEndTime(e.target.value)} placeholder="End of video" inputMode="text" /></div>
            </label>
          </div>
          <small className="hint">Use seconds (90), mm:ss (1:30) or hh:mm:ss. Only this stretch is cut into parts.</small>

          <div className="step-label settings-label">03 / PARTS</div>
          <div className="settings-grid three">
            <label className="field-label">PART LENGTH (SEC)
              <div className="url-input"><Clock3 size={17}/><input type="number" min="5" max="600" value={duration} onChange={e => setDuration(Number(e.target.value) || 5)} /></div>
            </label>
            <label className="field-label">FIRST PART NUMBER
              <div className="url-input"><Hash size={17}/><input type="number" min="1" max="9999" value={firstPart} onChange={e => setFirstPart(e.target.value)} /></div>
            </label>
            <label className="field-label">LABEL POSITION
              <div className="select-wrap"><Play size={16}/><select value={position} onChange={e => setPosition(e.target.value)}><option value="top">Top center</option><option value="center">Center</option><option value="bottom">Bottom center</option></select></div>
            </label>
          </div>
          <div className="chips">{LENGTHS.map(s => <button key={s} type="button" className={duration === s ? 'chip active' : 'chip'} onClick={() => setDuration(s)}>{s < 120 ? `${s}s` : '2 min'}</button>)}</div>

          <div className="step-label settings-label">04 / OUTPUT SIZE</div>
          <div className="size-grid">
            {SIZES.map(s => (
              <button key={s.id} type="button" className={size === s.id ? 'size-card active' : 'size-card'} onClick={() => setSize(s.id)}>
                <span className="ratio-box"><i style={{ aspectRatio: ratioOf(s) }}/></span>
                <b>{s.name}</b><small>{s.note}</small>
              </button>
            ))}
          </div>
          {size === 'custom' && (
            <div className="settings-grid" style={{ marginTop: 14 }}>
              <label className="field-label">WIDTH (PX)<div className="url-input"><input type="number" min="240" max="4096" value={width} onChange={e => setWidth(Number(e.target.value))} /></div></label>
              <label className="field-label">HEIGHT (PX)<div className="url-input"><input type="number" min="240" max="4096" value={height} onChange={e => setHeight(Number(e.target.value))} /></div></label>
            </div>
          )}
          {size !== 'original' && (
            <div className="chips" style={{ marginTop: 14 }}>
              <span className="chip-label">WHEN RATIOS DIFFER</span>
              {[['blur', 'Blurred background'], ['fill', 'Crop to fill'], ['fit', 'Black bars']].map(([id, name]) =>
                <button key={id} type="button" className={fit === id ? 'chip active' : 'chip'} onClick={() => setFit(id)}>{name}</button>)}
            </div>
          )}

          <div className="step-label settings-label">05 / SUBTITLES</div>
          <button type="button" role="switch" aria-checked={subtitles} className={subtitles ? 'toggle on' : 'toggle'} onClick={() => setSubtitles(v => !v)}>
            <span className="knob"/><Captions size={17}/> Add auto subtitles <small>{subtitles ? 'On · speech is transcribed locally' : 'Off'}</small>
          </button>
          {subtitles && (
            <>
              <div className="style-grid">
                {SUB_STYLES.map(s => (
                  <button key={s.id} type="button" className={subStyle === s.id ? 'style-card active' : 'style-card'} onClick={() => setSubStyle(s.id)}>
                    <span className={`sample ${s.id}`}>{s.id === 'mix' ? 'ALL OF THEM' : 'SAMPLE TEXT'}</span>
                    <b>{s.name}</b><small>{s.note}</small>
                  </button>
                ))}
              </div>
              <label className="field-label" style={{ marginTop: 14, display: 'block' }}>SPOKEN LANGUAGE
                <div className="select-wrap"><Captions size={16}/><select value={subLang} onChange={e => setSubLang(e.target.value)}><option value="auto">Detect automatically</option><option value="en">English</option><option value="hi">Hindi</option></select></div>
              </label>
              <small className="hint">The first run downloads a speech model (about 150 MB). Subtitle timing may need a quick check on noisy audio.</small>
            </>
          )}

          <div className="preview-row">
            <div><div className="step-label">06 / LABEL PREVIEW</div><p>Parts will be numbered PART {first}, PART {first + 1}, PART {first + 2}…</p></div>
            <div className={`label-preview ${position}`}><b>PART {first}</b></div>
          </div>

          <button className="generate" type="submit" disabled={busy || running}>
            {busy ? <LoaderCircle className="spin" size={18}/> : <Scissors size={18}/>}
            {busy ? 'Starting...' : 'Generate all clips'} <span>→</span>
          </button>
        </form>

        {error && <div className="alert error"><AlertCircle size={18}/>{error}</div>}

        {job && (
          <section className="job-card">
            <div className="job-top">
              <div><div className="step-label">PROCESSING STATUS</div><h3>{completed ? 'Your clips are ready' : job.status === 'failed' ? 'Something went wrong' : 'Making your clips...'}</h3></div>
              {completed ? <CheckCircle2 className="success-icon" size={25}/> : job.status === 'failed' ? <AlertCircle className="error-icon" size={25}/> : <LoaderCircle className="spin accent-icon" size={24}/>}
            </div>
            <div className="progress-meta"><span>{job.message || job.status}</span><b>{job.progress || 0}%</b></div>
            <div className="progress-track"><div style={{ width: `${job.progress || 0}%` }}/></div>
            {job.error && <p className="job-error">{job.error}</p>}
            {completed && <>
              <div className="clip-summary"><FolderArchive size={21}/><div><b>{job.clips?.length || job.clip_count || 0} clips created</b><small>Numbered MP4 files · ZIP archive</small></div></div>
              <a className="download" href={`${API}/api/jobs/${job.job_id}/download`}><Download size={18}/> Download all clips (.ZIP)</a>
              <div className="clip-list">{job.clips?.map(name => <a key={name} href={`${API}/api/jobs/${job.job_id}/clips/${name}`}><FileVideo size={15}/>{name}<Download size={14}/></a>)}</div>
            </>}
          </section>
        )}
      </section>

      <section className="steps">
        <div><span>01</span><b>Drop a source</b><small>YouTube link or video file</small></div>
        <div><span>02</span><b>Trim, size, caption</b><small>Range, format and subtitle style</small></div>
        <div><span>03</span><b>Download ZIP</b><small>Every part, in one folder</small></div>
      </section>
      <footer><span>AutoClip Studio</span><span>Local-first video workflow · v2.0</span></footer>
    </main>
  )
}
