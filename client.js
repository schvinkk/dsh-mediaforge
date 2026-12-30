// Client half of @schvinkk/dsh-mediaforge.
// Adds a MediaForge workspace panel to the DSH Web sidebar / main area and
// the plugin detail page. It only reads the local MediaForge /api/health
// endpoint; the host-side tools start the service on demand.
window.__ModuleLoader__.load({
  id: '@schvinkk/dsh-mediaforge',
  factory: (require) => {
    const React = require('react')
    const { useEffect, useState, useCallback } = React
    const h = React.createElement
    const NS = 'mediaforgePlugin'
    const NS_SIDEBAR = 'mediaforgeSidebar'

    const en = {
      title: 'MediaForge', subtitle: 'Creator Studio · DSH plugin',
      status: 'Local service', online: 'Connected', offline: 'Not running yet',
      offlineHint: 'Say “use MediaForge to write a Xiaohongshu note” in chat; the plugin will start the local service automatically on first use.',
      open: 'Open MediaForge workspace', refresh: 'Refresh',
      toolsTitle: 'What you can ask for',
      tool1: 'Quick Create content kit: idea + notes → titles, hooks, outline, draft, cards, hashtags',
      tool2: 'Pre-publish diagnostics: title clarity, claims to verify, structure and source reminders',
      tool3: 'Manual publishing checklist for WeChat, Xiaohongshu, Douyin, Weibo, Baijiahao, Zhihu, Toutiao',
      privacy: 'Default mode is local rules: no AI call, no upload, no fees. AI mode is optional after configuring a model in the workspace.',
      version: 'Version', address: 'Workspace address',
    }
    const zh = {
      title: '小K自媒体工坊', subtitle: 'MediaForge · DSH 插件',
      status: '本地服务', online: '已连接', offline: '尚未启动',
      offlineHint: '在对话里直接说「用 MediaForge 写一篇小红书笔记」，插件首次调用工具时会自动启动本地服务。',
      open: '打开 MediaForge 工作台', refresh: '刷新',
      toolsTitle: '你可以直接这样用',
      tool1: '快速创作内容包：一个想法 + 几条素材 → 5 个标题、开头钩子、大纲、正文初稿、图卡要点与话题标签',
      tool2: '发布前内容体检：标题信息量、需核实的数字与绝对化措辞、段落结构、来源提醒',
      tool3: '7 平台人工发布检查清单：公众号 / 小红书 / 抖音 / 微博 / 百家号 / 知乎 / 今日头条',
      privacy: '默认使用本地规则模式：不调用 AI、不上传素材、不产生费用；需要时可在工作台配置模型后使用 AI 模式。',
      version: '版本', address: '工作台地址',
    }

    const workspaceBase = () => 'http://' + (window.location.hostname || '127.0.0.1') + ':8765'

    function useMediaForgeHealth() {
      const [health, setHealth] = useState(null)
      const [checked, setChecked] = useState(false)
      const load = useCallback(async () => {
        try {
          const response = await fetch(workspaceBase() + '/api/health')
          if (!response.ok) throw new Error('HTTP ' + response.status)
          const data = await response.json()
          setHealth(data && data.ok ? data : null)
        } catch (e) {
          setHealth(null)
        } finally {
          setChecked(true)
        }
      }, [])
      useEffect(() => {
        load()
        const timer = setInterval(load, 10000)
        return () => clearInterval(timer)
      }, [load])
      return { health, checked, reload: load }
    }

    function Panel(props) {
      const t = props.t || ((key) => (zh[key] || key))
      const { health, checked, reload } = useMediaForgeHealth()
      const base = workspaceBase()
      const box = {
        border: '0.5px solid var(--dsw-alias-border-l4, #ddd)',
        borderRadius: 'var(--dsw-radius-md, 10px)',
        padding: '12px',
        marginBottom: '10px',
        background: 'var(--dsw-alias-bg-base, transparent)',
      }
      const row = { display: 'flex', justifyContent: 'space-between', gap: '10px', fontSize: '12px', padding: '3px 0' }
      const label = { color: 'var(--dsw-alias-label-secondary, #666)', minWidth: '92px' }
      const val = { wordBreak: 'break-all', textAlign: 'right', flex: '1', fontFamily: 'monospace' }
      const btn = {
        display: 'inline-block', textDecoration: 'none', cursor: 'pointer', font: 'inherit',
        background: 'var(--dsw-alias-interactive-bg-hover, #f2f2f2)',
        color: 'var(--dsw-alias-label-primary, inherit)',
        border: '0.5px solid var(--dsw-alias-border-l4, #ddd)',
        borderRadius: 'var(--dsw-radius-md, 8px)', padding: '5px 12px', fontSize: '12px',
      }
      const primary = { ...btn, background: '#1f7a6d', borderColor: '#1f7a6d', color: '#fff' }

      return h('div', { style: { padding: '14px', color: 'var(--dsw-alias-label-primary, inherit)', fontSize: '13px', lineHeight: '1.65' } },
        h('div', { style: { marginBottom: '12px' } },
          h('div', { style: { fontSize: '15px', fontWeight: 700 } }, t('title')),
          h('div', { style: { color: 'var(--dsw-alias-label-secondary, #666)', fontSize: '12px' } }, t('subtitle')),
        ),
        h('div', { style: box },
          h('div', { style: { fontWeight: 600, marginBottom: '6px' } }, t('status')),
          h('div', { style: row }, h('span', { style: label }, t('status')),
            h('span', { style: val }, !checked ? '…' : (health ? t('online') : t('offline')))),
          h('div', { style: row }, h('span', { style: label }, t('version')),
            h('span', { style: val }, health ? String(health.version || '—') : '—')),
          h('div', { style: row }, h('span', { style: label }, t('address')),
            h('span', { style: val }, base)),
          health
            ? null
            : h('p', { style: { color: 'var(--dsw-alias-label-secondary, #666)', fontSize: '12px', margin: '8px 0 0' } }, t('offlineHint')),
          h('div', { style: { display: 'flex', gap: '8px', flexWrap: 'wrap', marginTop: '10px' } },
            h('a', { href: base, target: '_blank', rel: 'noreferrer', style: primary }, t('open')),
            h('button', { type: 'button', onClick: reload, style: btn }, t('refresh')),
          ),
        ),
        h('div', { style: box },
          h('div', { style: { fontWeight: 600, marginBottom: '6px' } }, t('toolsTitle')),
          h('ul', { style: { margin: 0, paddingLeft: '18px', fontSize: '12px', lineHeight: '1.9' } },
            h('li', null, t('tool1')),
            h('li', null, t('tool2')),
            h('li', null, t('tool3')),
          ),
        ),
        h('p', { style: { color: 'var(--dsw-alias-label-secondary, #666)', fontSize: '12px', margin: 0 } }, t('privacy')),
      )
    }

    function PanelIcon(props) {
      const size = (props && props.size) || 18
      return h('svg', {
        width: size, height: size, viewBox: '0 0 24 24', fill: 'none',
        stroke: 'currentColor', strokeWidth: '1.6', strokeLinecap: 'round', strokeLinejoin: 'round',
      },
        h('path', { d: 'M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v8A2.5 2.5 0 0 1 17.5 17H9l-4.5 3v-3.2A2.5 2.5 0 0 1 4 14.5z' }),
        h('path', { d: 'M8 8.5h8M8 12h5' }),
      )
    }

    function apply(ctx) {
      if (ctx.effect && ctx.locale && ctx.locale.register) {
        ctx.effect(() => ctx.locale.register(NS, { en, zh }), 'dsh-mediaforge: locale')
        ctx.effect(() => ctx.locale.register(NS_SIDEBAR, { en, zh }), 'dsh-mediaforge: sidebar locale')
      }
      ctx.slots.inject('sidebar.panellist', () =>
        ctx.slots.register({
          name: 'sidebar.panellist', id: 'dsh-mediaforge', order: 61, label: zh.title,
        }, PanelIcon)
      )
      ctx.slots.inject('main', () =>
        ctx.slots.register({
          name: 'main', key: 'dsh-mediaforge',
        }, () => h(Panel, {}))
      )
      ctx.slots.inject('plugins.bundle.config', () =>
        ctx.slots.register({
          name: 'plugins.bundle.config',
          key: '@schvinkk/dsh-mediaforge',
          locale: NS,
        }, Panel)
      )
    }

    return { inject: ['slots', 'locale'], apply }
  },
})
