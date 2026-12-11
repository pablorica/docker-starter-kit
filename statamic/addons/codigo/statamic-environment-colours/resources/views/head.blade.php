{{-- Environment Colours: {{ $env['key'] }} --}}
@php
    $css = fn ($value) => preg_replace('/[^#a-zA-Z0-9(),.%\s-]/', '', (string) $value);
    $colour = $css($env['colour'] ?? '#b32d2e');
    $colourText = $css($env['colour_text'] ?? '#ffffff');
    $accent = $css($env['accent'] ?? $colour);
    $accentText = $css($env['accent_text'] ?? $colourText);
    $stripe = max(0, (int) ($display['stripe'] ?? 0));
    [$vertical, $horizontal] = array_pad(explode('-', (string) ($display['badge_position'] ?? 'bottom-left')), 2, 'left');
    $vertical = $vertical === 'top' ? 'top' : 'bottom';
    $horizontal = $horizontal === 'right' ? 'right' : 'left';
    $offset = $vertical === 'top' ? max(12, $stripe + 8) : 12;
@endphp
<style id="environment-colours">
    :root {
        --environment-colour: {{ $colour }};
        --environment-colour-text: {{ $colourText }};
        --environment-accent: {{ $accent }};
        --environment-accent-text: {{ $accentText }};
    }
@if ($stripe > 0)
    html::before {
        content: '';
        position: fixed;
        inset: 0 0 auto 0;
        height: {{ $stripe }}px;
        background: var(--environment-colour);
        z-index: 2147483000;
        pointer-events: none;
    }
@endif
@if ($display['header'])
    /* Statamic 6: the header takes its colour from the theme. */
    :root, :root.dark {
        --theme-color-global-header-bg: var(--environment-colour) !important;
    }
    /* Statamic 4 and 5: white (or dark) top bar. */
    .global-header {
        background: var(--environment-colour) !important;
        color: var(--environment-colour-text) !important;
    }
    .global-header .nav-toggle,
    .global-header .global-header-icon-button,
    .global-header .head-link > a,
    .global-header .head-link > button {
        color: var(--environment-colour-text) !important;
    }
    .global-header .global-header-icon-button:hover {
        background: rgb(0 0 0 / 0.15) !important;
        border-color: transparent !important;
    }
    /* Statamic 4/5: logo and icons (v4 has no .logo class or icon-button class). */
    .global-header .logo path,
    .global-header a > div > svg path {
        fill: var(--environment-colour-text) !important;
    }
    .global-header .head-link .text-gray,
    .global-header .head-link svg {
        color: var(--environment-colour-text) !important;
    }
    html:not(.dark) .global-header .global-search {
        background: #fff;
    }
@endif
@if ($display['badge'])
    #environment-colours-badge {
        position: fixed;
        {{ $vertical }}: {{ $offset }}px;
        {{ $horizontal }}: 12px;
        z-index: 2147483001;
        padding: 4px 12px;
        border-radius: 999px;
        background: var(--environment-accent);
        color: var(--environment-accent-text);
        font: 700 11px/1.5 system-ui, -apple-system, 'Segoe UI', sans-serif;
        letter-spacing: 0.06em;
        box-shadow: 0 1px 4px rgb(0 0 0 / 0.3);
        pointer-events: none;
        user-select: none;
    }
    @media print { #environment-colours-badge { display: none; } }
@endif
</style>
@if ($display['badge'] || $display['title_prefix'])
<script>
    (function () {
        var label = @json($env['label'] ?? strtoupper($env['key']));
        var description = @json($env['description'] ?? '');
@if ($display['badge'])
        function badge() {
            if (! document.body || document.getElementById('environment-colours-badge')) return;
            var el = document.createElement('div');
            el.id = 'environment-colours-badge';
            el.setAttribute('role', 'status');
            el.title = description;
            el.textContent = '● ' + label;
            document.body.appendChild(el);
        }
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', badge);
        } else {
            badge();
        }
@endif
@if ($display['title_prefix'])
        var prefix = '[' + label + '] ';
        function title() {
            if (document.title.indexOf(prefix) !== 0) document.title = prefix + document.title;
        }
        title();
        // Statamic 6 changes the title on each page without a reload.
        new MutationObserver(title).observe(document.head, { subtree: true, childList: true, characterData: true });
@endif
    })();
</script>
@endif
