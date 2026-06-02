# Rasa Job Assistant

A conversational **job-application assistant** built on [Rasa](https://rasa.com)
(NLU + Core) with a custom action server. The bot walks a user through pasting a
job ad, reconciling the job title, asking position/industry-specific questions,
and generating a tailored cover letter and resume.

This is real-world, de-branded reference code from a production chatbot. It is
published as a **learning resource and starting point** — the action server was
tightly coupled to a backend API and S3, so external hosts and credentials have
been replaced with placeholders. Expect to wire it up to your own backend.

## Layout

```
bot/                        Rasa bot definition
  config.yml                NLU pipeline + policies
  domain.yml                Intents, entities, slots, responses, forms
  data/
    nlu.md                  Training examples
    stories.md              Conversation stories
    names.csv, positions.csv, startups_filtered.csv   Lookup/training data
  credentials.yml           Channel credentials (placeholders)
  endpoints.yml             Action + tracker-store endpoints (placeholders)

actions/                    Custom action server (rasa-sdk)
  actions.py                The action implementations
  jobassistant_coverletter/ Cover-letter & resume generation package
  JobTitleClassifier/       kNN job-title classifier (see also the standalone repo)
```

## Setup

```bash
pip install -r requirements.txt          # rasa-sdk 1.1.x era
cp .env.example .env                      # fill in your backend + credentials
```

Train and run the bot (Rasa 1.x):

```bash
cd bot
rasa train
rasa run --enable-api            # bot server
rasa run actions                 # in another terminal: action server
```

> Pin compatible `rasa`/`rasa-sdk` versions — this code targets the Rasa 1.x
> API (`rasa-sdk==1.1.1`). Migrating to Rasa 3.x requires updating
> `domain.yml`/`stories` to the newer formats.

## Configuration

All external integration points (backend host, DB credentials, Redis, S3) are
read from environment variables / placeholder constants — see `.env.example`,
`bot/endpoints.yml`, and `bot/credentials.yml`. Never commit real secrets.

## Related

- The job-title classifier here is the same engine published standalone with
  cleaner packaging and docs.
- The cover-letter generation logic mirrors the `resume-cover-letter-api` service.

## License

MIT — see [LICENSE](LICENSE).
