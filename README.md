```php
<?php

final readonly class Haikal
{
    public function __construct(
        public string $name = 'Haikal',
        public string $campus = 'Universitas Negeri Malang',
        public string $focus = 'Web Development (Laravel & PHP)',
        public array $stack = [
            'PHP',
            'Laravel',
            'MySQL',
            'JavaScript',
            'Bootstrap',
            'Docker',
        ],
        public array $contact = [
            'github' => 'https://github.com/Kallwann1',
            'email' => 'ridwanfahri2504@gmail.com',
        ],
    ) {}

    public function build(): string
    {
        return 'clean, working web apps';
    }

    public function iterate(): string
    {
        return 'ship, measure, refine';
    }
}

$me = new Haikal();
$me->build();
```

### GitHub Analytics

<p align="center">
  <img src="./profile-summary-card-output/tokyonight/0-profile-details.svg" alt="Kallwann1 GitHub profile details" />
</p>

<p align="center">
  <img height="165" src="https://streak-stats.demolab.com?user=Kallwann1&theme=tokyonight&hide_border=true" alt="Kallwann1 GitHub streak stats" />
  <img height="165" src="./profile-summary-card-output/tokyonight/1-repos-per-language.svg" alt="Kallwann1 top languages by repo" />
</p>
