const byId = id => document.getElementById(id)
const strategies = {
  S1: 'S1 · Traceback only', S2: 'S2 · Code context', S3: 'S3 · Agent',
  'S3-without-read_file': 'S3 without file reading',
  'S3-without-search': 'S3 without search',
  'S3-without-run_tests': 'S3 without test runs',
  'S3-without-pdb': 'S3 without pdb'
}
const outcomes = {
  fixed: 'Fixed', target_failed: 'Test still failed', invalid: 'Invalid edit', rejected: 'Blocked by policy',
  regression: 'Regression'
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

const names = { api: 'GPT-4.1 mini', ollama: 'Qwen2.5-Coder 1.5B' }
const fixed = rows => rows.filter(r => r.status === 'fixed').length
const sum = (rows, key) => rows.reduce((total, row) => total + row[key], 0)

function drawBar(container, backend, rows) {
  const values = rows.map(r => r.seconds).sort((a,b) => a-b)
  const median = (values[Math.floor((values.length-1)/2)] + values[Math.floor(values.length/2)]) / 2
  const heading = document.createElement('div')
  heading.className = 'row-title'
  const title = document.createElement('strong')
  title.textContent = names[backend]
  const stats = document.createElement('span')
  const cost = backend === 'api' ? ' · $' + sum(rows,'cost_usd').toFixed(3) : ''
  stats.textContent = fixed(rows) + '/' + rows.length + ' fixed · ' + median.toFixed(2) + ' s' + cost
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
  container.append(heading,bar)
}

function start(datasets) {
  const attempts = datasets.flatMap(data => data.attempts.map(row => ({...row, backend:data.backend})))
  byId('chart').replaceChildren()
  for (const [value,name] of Object.entries(strategies)) {
    byId('strategy').add(new Option(name,value))
    const group = document.createElement('div')
    group.className = 'comparison'
    const title = document.createElement('h3')
    title.textContent = name
    group.append(title)
    for (const data of datasets) {
      const rows = data.attempts.filter(r => r.condition === value)
      if (rows.length) drawBar(group, data.backend, rows)
    }
    byId(value.includes('without') ? 'ablation' : 'chart').append(group)
  }
  byId('effect').textContent = 'Neither model called a tool with all four available. GPT-4.1 mini made no calls in the four variations either. Qwen made 12 calls with pdb removed. These results tell us little about which tool helps most.'
  for (const [value,name] of Object.entries(outcomes)) byId('outcome').add(new Option(name,value))
  attempts.sort((a,b) => a.case.localeCompare(b.case,'en',{numeric:true}))
  function update() {
    const query = byId('query').value.toLowerCase().trim()
    const strategy = byId('strategy').value
    const status = byId('outcome').value
    const model = byId('model').value
    const matches = attempts.filter(r => r.case.toLowerCase().includes(query)
      && (!model || r.backend === model) && (!strategy || r.condition === strategy) && (!status || r.status === status))
    summarize(matches)
    const body = byId('results')
    body.replaceChildren()
    for (const row of matches) {
      const tr = body.insertRow()
      if (row.status === 'fixed') tr.className = 'success'
      const tokens = row.input_tokens == null || row.output_tokens == null
        ? '—' : row.input_tokens + row.output_tokens
      const price = row.backend === 'api' ? row.cost_usd.toFixed(6) : 'Local'
      const modelName = row.backend === 'api' ? 'GPT-4.1 mini' : 'Qwen 1.5B'
      const cells = [row.case, modelName, strategies[row.condition], outcomes[row.status],
        row.seconds.toFixed(2), tokens, price, row.steps, row.tool_calls, row.passing ?? '—']
      for (const value of cells) {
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

Promise.all(['azure', 'ollama'].map(async name => {
  const response = await fetch(name + '.json')
  if (!response.ok) throw new Error('Missing ' + name)
  return response.json()
})).then(start).catch(() => {
  byId('chart').textContent = 'Could not load the results. The attempt CSV is linked below.'
})
