<?php

namespace Codigo\EnvironmentColours\Console;

use Codigo\EnvironmentColours\Environment;
use Illuminate\Console\Command;
use Statamic\Console\RunsInPlease;

class StatusCommand extends Command
{
    use RunsInPlease;

    protected $signature = 'environment-colours:status {--url= : Check this URL instead of APP_URL}';

    protected $description = 'Show which environment the Control Panel colours detect';

    public function handle(Environment $environment): int
    {
        $config = config('environment-colours');
        $url = $this->option('url') ?: (string) config('app.url');

        $this->line('Enabled:  '.(($config['enabled'] ?? true) ? 'yes' : 'no'));
        $this->line('Detect:   '.($config['detect'] ?? 'auto'));
        $this->line('URL:      '.$url.'  ('.(Environment::key($url) ?: 'not a valid http(s) URL').')');
        $this->line('APP_ENV:  '.app()->environment());
        $this->newLine();

        $rows = [];
        foreach ($environment->environments() as $key => $env) {
            $rows[] = [$key, implode(', ', $environment->urls($env)) ?: '-', implode(', ', (array) ($env['app_env'] ?? [])) ?: '-', $env['label'] ?? '', $env['colour'] ?? ''];
        }
        $this->table(['Environment', 'URLs', 'APP_ENV', 'Label', 'Colour'], $rows);

        $match = ($config['enabled'] ?? true)
            ? $environment->detectFor($url, (string) app()->environment())
            : null;

        $match
            ? $this->info("Detected: {$match}")
            : $this->warn('Detected: unrecognised (the Control Panel keeps its normal colours)');

        $this->line('<comment>In the browser the URL the CP is opened on is used, not APP_URL.</comment>');

        return self::SUCCESS;
    }
}
