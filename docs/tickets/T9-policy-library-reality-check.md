# T9: What's really in the policy library?

## User story

As the Claims Operations Director, I want to know which policies have documents we can search and
which don't, so that nobody trusts a search answer for a policy whose wording isn't there.

## Status

Done (17 Dec): built, tested and in the Week 2 pull request [#29](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/29).

## Background

We were told that since January every policy is in Polaris, so it should be searchable. Polaris
holds the policy *records* (numbers, dates, limits). The policy *documents* (declarations and
wording) are a separate store, and the desk doesn't search them today. In the sample we were given,
most policies line up, but not all:

- JVM-HO-22118 is in the latest Polaris extract (0043) but has no policy document, and its start
  date comes through as month 13, so the import sets that row aside.
- Claims 250871 and 250902 still carry their pre-January coverage. On 250902 the dwelling limit
  never came over.
- 35 of the 215 documents cover 2023 and 2024 terms, before the January move. We don't know yet if
  every older term is in the store. Agnes Mulvaney is checking with her team (14 December).
- One policy can have several documents. JVM-HO-20481 was amended on 28 October
  (JVM-DOC-HO-20481-2026-A1 replaces the original), after claim 260014's loss on 24 October.

## Done when

- [x] A short report lists, for every policy in the desk and in the Polaris extracts, which
      documents it has, and flags any policy with none.
- [x] Until Agnes's team confirms, JVM-HO-22118 and the 2023 and 2024 terms are marked
      **unknown**, not missing and not complete, and the screen says which.
- [x] The JVM-HO-22118 row stays set aside and visible in the import rejects. We don't drop it or
      guess the date (Agnes thinks day and month may be swapped; that's not confirmed).
- [x] When a claim's policy has no document, or its documents are unknown, the search tells the
      adjuster that plainly and returns no passage. It never shows a nearby policy's wording
      instead (T10).
- [x] It lists every policy with more than one document (renewals and amendments) and the dates
      each one is in force.
- [x] It says which claims depend on old-format coverage or older documents, and what the adjuster
      sees today.
- [x] Gaps go to Dana by email the same day we find them, and the open ones are called out in
      Monday's demo. (Emailed Dana 17 Dec.)
- [x] A script can run the same check again, prints counts and document ids only, and never
      prints policyholder details.
- [x] We don't change, fix or re-migrate any record. We only report.

## Not in this ticket

Running the check against all ~120,000 live policies, or adding missing documents.

## Pointers

Policy documents are in `fixtures/policy_documents/` and `fixtures/policy_documents/corpus/`.
Each document's header has **Replaces** and **Reason for this version** when it's an amendment.
Polaris extracts are in `fixtures/polaris/`. Read coverage only through `coverage_view`.
