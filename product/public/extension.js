// Generated from product/validation/extension/results.json by views.py.
export default {
  "title": "Does adaptive search cut both median and tail latency?",
  "answer": "At 99.572% recall with a warm cache, adaptive search cut the median from 9.33 to 7.38 µs, but raised the 95th percentile from 16.88 to 22.46 µs.",
  "metric": "95th percentile latency (µs)",
  "unit": " µs",
  "digits": 2,
  "method": "One Apple M4 worker timed 165,888 C++ searches in randomized order over 3,072 MNIST queries, three graphs and three passes. Each call followed a warm repeat or a 64 MiB cache sweep. We mixed measured 36- and 48-step latency distributions to match aggregate recall exactly.",
  "boundary": "The matched mix uses observed recall for comparison. A calibration-only mix is reported separately. The sweep perturbs caches without guaranteeing eviction.",
  "source": "MNIST · C++ graph queries and paired timing archive",
  "sourceUrl": "https://github.com/cvdfoundation/mnist",
  "key": "search",
  "tag": "165,888 searches",
  "teaser": "At matched recall, adaptive search was faster at the median and slower at the 95th percentile.",
  "action": "Inspect latency",
  "filter": "Measure",
  "code": "https://github.com/limingrui679-design/exact-ranked-retrieval/tree/main/product/validation/extension",
  "views": [
    {
      "name": "Tail latency",
      "note": "Lower is faster. The fixed mixture matches measured recall in expectation. The swept condition touches 64 MiB between calls.",
      "rows": [
        [
          "Warm · Fixed mix",
          16.875,
          "Median 9.333 µs · 99.572% recall · 27,648 paired trials"
        ],
        [
          "Warm · Adaptive",
          22.459,
          "Median 7.375 µs · 99.572% recall · 27,648 paired trials"
        ],
        [
          "Swept · Fixed mix",
          70.667,
          "Median 35.791 µs · 99.572% recall · 27,648 paired trials"
        ],
        [
          "Swept · Adaptive",
          82.542,
          "Median 32.667 µs · 99.572% recall · 27,648 paired trials"
        ]
      ],
      "metric": "95th percentile latency (µs)",
      "unit": " µs",
      "digits": 2
    },
    {
      "name": "Matched recall · Median",
      "note": "Each comparison uses the same queries. These are single-worker timings on the recorded machine.",
      "rows": [
        [
          "Warm · Fixed mix",
          9.333,
          "Median 9.333 µs · 95th percentile 16.875 µs"
        ],
        [
          "Warm · Adaptive",
          7.375,
          "Median 7.375 µs · 95th percentile 22.459 µs"
        ],
        [
          "Swept · Fixed mix",
          35.791,
          "Median 35.791 µs · 95th percentile 70.667 µs"
        ],
        [
          "Swept · Adaptive",
          32.667,
          "Median 32.667 µs · 95th percentile 82.542 µs"
        ]
      ],
      "metric": "Median query latency (µs)",
      "unit": " µs",
      "digits": 3
    },
    {
      "name": "Calibration only · Median",
      "note": "Calibration fixes the baseline before the test. The mixture attained 99.621% recall versus 99.572% adaptive.",
      "rows": [
        [
          "Warm · Fixed mix",
          9.75,
          "Median 9.750 µs · 95th percentile 17.625 µs"
        ],
        [
          "Warm · Adaptive",
          7.375,
          "Median 7.375 µs · 95th percentile 22.459 µs"
        ],
        [
          "Swept · Fixed mix",
          37.125,
          "Median 37.125 µs · 95th percentile 72.792 µs"
        ],
        [
          "Swept · Adaptive",
          32.667,
          "Median 32.667 µs · 95th percentile 82.542 µs"
        ]
      ],
      "metric": "Median query latency (µs)",
      "unit": " µs",
      "digits": 3
    },
    {
      "name": "Calibration only · 95th percentile",
      "note": "Calibration fixes the baseline before the test. The mixture attained 99.621% recall versus 99.572% adaptive.",
      "rows": [
        [
          "Warm · Fixed mix",
          17.625,
          "Median 9.750 µs · 95th percentile 17.625 µs"
        ],
        [
          "Warm · Adaptive",
          22.459,
          "Median 7.375 µs · 95th percentile 22.459 µs"
        ],
        [
          "Swept · Fixed mix",
          72.792,
          "Median 37.125 µs · 95th percentile 72.792 µs"
        ],
        [
          "Swept · Adaptive",
          82.542,
          "Median 32.667 µs · 95th percentile 82.542 µs"
        ]
      ],
      "metric": "95th percentile query latency (µs)",
      "unit": " µs",
      "digits": 3
    },
    {
      "name": "Paired changes",
      "note": "Positive values mean adaptive search took longer. Intervals use the paired resampling procedure described in the source.",
      "rows": [
        [
          "Warm · Median",
          -1.958,
          "Adaptive minus the matched mixture",
          [
            -2.571,
            -1.292
          ]
        ],
        [
          "Warm · 95th percentile",
          5.584,
          "Adaptive minus the matched mixture",
          [
            4.3873,
            7.0294
          ]
        ],
        [
          "Swept · Median",
          -3.124,
          "Adaptive minus the matched mixture",
          [
            -5.0,
            -0.875
          ]
        ],
        [
          "Swept · 95th percentile",
          11.875,
          "Adaptive minus the matched mixture",
          [
            8.667,
            16.75
          ]
        ]
      ],
      "metric": "Change in latency (µs)",
      "unit": " µs",
      "digits": 3
    }
  ]
};
