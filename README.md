# icu-mortality-subgroup-audit

> **Work in progress.** The question, how to run it, results and limitations will be filled in
> from script outputs as the pipeline is built. No results are reported yet.

## Data

This project uses the **eICU Collaborative Research Database Demo v2.0.1**, openly available on
PhysioNet under the Open Data Commons Open Database License v1.0 (ODbL). The data is **not**
included in this repository; `scripts/download_data.py` downloads it into `data/raw/` (git-ignored)
and verifies each file against PhysioNet's `SHA256SUMS.txt`.

PhysioNet describes the demo as "selected from 20 of the larger hospitals"; the downloaded data
contains 186 distinct hospital IDs. See [DECISIONS.md](DECISIONS.md).

### Citations

Please cite the dataset, the original publication and PhysioNet, as PhysioNet asks:

- Johnson, A., Pollard, T., Badawi, O., & Raffa, J. (2021). eICU Collaborative Research Database
  Demo (version 2.0.1). *PhysioNet*. RRID:SCR_007345. https://doi.org/10.13026/4mxk-na84
- Pollard, T. J., Johnson, A. E. W., Raffa, J. D., Celi, L. A., Mark, R. G., & Badawi, O. (2018).
  The eICU Collaborative Research Database, a freely available multi-center database for critical
  care research. *Scientific Data*. https://doi.org/10.1038/sdata.2018.178
- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G.,
  & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. *Nature Health*.
  https://doi.org/10.1038/s44360-026-00096-z

## Next steps

- **Temperature:** dropped because it is missing in 92.4% of first-24h stays in `vitalPeriodic`
  (pre-cohort). Most eICU sites chart temperature in `nurseCharting`; recovering it from there
  (parsing free-text values and units) would add a core vital sign.

## License

Code: MIT (see [LICENSE](LICENSE)). Data: ODbL v1.0, from PhysioNet; not redistributed here.
