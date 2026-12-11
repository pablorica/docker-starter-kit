<?php

namespace Codigo\EnvironmentColours;

use Illuminate\Http\Request;

class Environment
{
    public function __construct(protected array $config)
    {
    }

    /**
     * The key of the matching environment ('production', 'staging', ...) or null.
     */
    public function detect(?Request $request = null): ?string
    {
        if (! ($this->config['enabled'] ?? true)) {
            return null;
        }

        return $this->detectFor($this->currentUrl($request), (string) app()->environment());
    }

    /**
     * Detection for a given URL and APP_ENV, following the 'detect' setting.
     */
    public function detectFor(string $url, string $appEnv): ?string
    {
        $mode = $this->config['detect'] ?? 'auto';

        if ($mode !== 'app_env' && ($key = $this->matchUrl($url))) {
            return $key;
        }

        return $mode !== 'url' ? $this->matchAppEnv($appEnv) : null;
    }

    /**
     * Settings of the matching environment, with its key, or null.
     */
    public function current(?Request $request = null): ?array
    {
        $key = $this->detect($request);

        return $key ? ['key' => $key] + $this->environments()[$key] : null;
    }

    public function environments(): array
    {
        return array_filter($this->config['environments'] ?? [], 'is_array');
    }

    public function currentUrl(?Request $request = null): string
    {
        $request ??= app()->runningInConsole() ? null : request();

        return $request ? $request->root() : (string) config('app.url');
    }

    public function matchUrl(string $url): ?string
    {
        $current = static::key($url);

        if ($current === '') {
            return null;
        }

        foreach ($this->environments() as $key => $environment) {
            foreach ($this->urls($environment) as $candidate) {
                if (static::key($candidate) === $current) {
                    return $key;
                }
            }
        }

        return null;
    }

    public function matchAppEnv(string $appEnv): ?string
    {
        foreach ($this->environments() as $key => $environment) {
            if (in_array($appEnv, (array) ($environment['app_env'] ?? []), true)) {
                return $key;
            }
        }

        return null;
    }

    /**
     * URLs of an environment: an array, or a comma-separated string from .env.
     */
    public function urls(array $environment): array
    {
        $urls = $environment['url'] ?? [];

        if (is_string($urls)) {
            $urls = explode(',', $urls);
        }

        return array_values(array_filter(array_map('trim', (array) $urls)));
    }

    /**
     * Normalise a URL to host[:port][/path], as the WordPress plugin does:
     * scheme, trailing slash and host case are ignored. Anything that is not a
     * plain http(s) URL gives ''.
     */
    public static function key(?string $url): string
    {
        $parts = parse_url(trim((string) $url));

        if (! $parts || empty($parts['host']) || empty($parts['scheme'])
            || ! in_array(strtolower($parts['scheme']), ['http', 'https'], true)
            || isset($parts['user']) || isset($parts['pass']) || isset($parts['query']) || isset($parts['fragment'])) {
            return '';
        }

        return strtolower($parts['host'])
            .(isset($parts['port']) ? ':'.$parts['port'] : '')
            .rtrim($parts['path'] ?? '', '/');
    }
}
