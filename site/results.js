const byId = id => document.getElementById(id)
const strategies = {
  S1: 'S1 · Traceback only', S2: 'S2 · Code context', S3: 'S3 · Agent',
  'S3-without-read_file': 'S3 without file reading',
  'S3-without-search': 'S3 without search',
  'S3-without-run_tests': 'S3 without test runs',
  'S3-without-pdb': 'S3 without pdb'
}
const outcomes = {
  fixed: 'Fixed', target_failed: 'Test still failed', invalid: 'Invalid edit', rejected: 'Blocked by policy'
}

function summarize(rows) {
  const box = byId('summary')
  box.replaceChildren()
  if (!rows.length) {
    box.textContent = 'No attempts match. Try a shorter bug ID or reset the filters.'
    return
  }
  const metrics = [
    ['Fixes', rows.filter(r => r.status === 'fixed').length],
    ['Reached Docker', rows.filter(r => r.passing != null).length],
    ['Blocked edits', rows.filter(r => r.status === 'rejected').length],
    ['Tool calls', rows.reduce((total, row) => total + row.tool_calls, 0)]
  ]
  for (const [label, value] of metrics) {
    const item = document.createElement('span')
    const count = document.createElement('strong')
    count.textContent = value
    item.append(count, ' ' + label)
    box.append(item)
  }
}

function drawBar(key, rows) {
  const values = rows.map(r => r.seconds).sort((a,b) => a-b)
  const median = (values[Math.floor((values.length-1)/2)] + values[Math.floor(values.length/2)]) / 2
  const heading = document.createElement('div')
  heading.className = 'row-title'
  const title = document.createElement('strong')
  title.textContent = strategies[key]
  const stats = document.createElement('span')
  stats.textContent = rows.filter(r => r.status === 'fixed').length + ' of ' + rows.length + ' fixed · ' + median.toFixed(2) + ' s median'
  heading.append(title, stats)
  const bar = document.createElement('div')
  bar.className = 'bar'
  bar.setAttribute('role','img')
  const labels = []
  for (const [status, description] of Object.entries(outcomes)) {
    const count = rows.filter(r => r.status === status).length
    labels.push(description + ' ' + count)
    if (!count) continue
    const segment = document.createElement('span')
    segment.className = status
    segment.style.width = (100 * count / rows.length) + '%'
    segment.title = description + ' · ' + count
    bar.append(segment)
  }
  bar.setAttribute('aria-label', labels.join(', '))
  byId(key.includes('without') ? 'ablation' : 'chart').append(heading,bar)
}

function start({attempts}) {
  byId('chart').replaceChildren()
  for (const [value,name] of Object.entries(strategies)) {
    byId('strategy').add(new Option(name,value))
    drawBar(value, attempts.filter(r => r.condition === value))
  }
  for (const [value,name] of Object.entries(outcomes)) byId('outcome').add(new Option(name,value))
  attempts.sort((a,b) => a.case.localeCompare(b.case,'en',{numeric:true}))
  function update() {
    const query = byId('query').value.toLowerCase().trim()
    const strategy = byId('strategy').value
    const status = byId('outcome').value
    const matches = attempts.filter(r => r.case.toLowerCase().includes(query)
      && (!strategy || r.condition === strategy) && (!status || r.status === status))
    summarize(matches)
    const body = byId('results')
    body.replaceChildren()
    for (const row of matches) {
      const tr = body.insertRow()
      if (row.status === 'fixed') tr.className = 'success'
      const tokens = row.input_tokens == null || row.output_tokens == null
        ? '—' : row.input_tokens + row.output_tokens
      for (const value of [row.case,strategies[row.condition],outcomes[row.status],row.seconds.toFixed(2),tokens,row.steps,row.tool_calls,row.passing ?? '—']) {
        tr.insertCell().textContent = value
      }
    }
    byId('count').textContent = matches.length + ' of ' + attempts.length + ' attempts'
  }
  byId('filters').addEventListener('input',update)
  byId('filters').addEventListener('reset',() => requestAnimationFrame(update))
  byId('filters').addEventListener('submit',e => e.preventDefault())
  update()
}

fetch('ollama.json').then(response => response.json()).then(start).catch(() => {
  byId('chart').textContent = 'Could not load the results. The attempt CSV is linked below.'
})
