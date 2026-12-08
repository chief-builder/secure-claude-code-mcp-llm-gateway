# Notes: broker-interactive-session

Next action: unit 2, the terminal trial.

## Unit 1: the output limit

- The bound is checked both ways: with it raised to 10,001 a test fails, and
  with it lowered to 9,999 the new test
  `test_route_may_allow_up_to_ten_thousand_output_tokens` fails. Before that
  test existed, lowering the bound was not noticed.
- The test routes in `lab_fixtures.py` keep 128. A route may allow less than
  the most, and the request tests use that.
- Measured: one piece of a streamed reply holding a four-letter word is 119
  bytes as the adapter writes it, so 8,811 such pieces fit in the 1 MiB limit
  on a reply. A reply near 10,000 tokens that arrives one token at a time is
  cut off; one that arrives several tokens at a time is not.
