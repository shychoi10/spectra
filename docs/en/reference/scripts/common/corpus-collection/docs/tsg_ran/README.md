# TSG RAN (Radio Access Network)

**English** · [한국어](../../../../../../../../scripts/common/corpus-collection/docs/tsg_ran/README.md)

3GPP TSG RAN develops radio access network standards and comprises five
working groups, RAN1 through RAN5.

## Data location

```
data/data_raw/{emails,meetings,change-requests,specs}/tsg_ran/{RAN1..5}/
logs/{...}/tsg_ran/{WG}/
```

## WG responsibilities and first NR email periods in scope

| WG | Responsibility | FTP path | First NR email period | Representative specifications |
|---|---|---|---|---|
| RAN1 | Physical layer | `tsg_ran/WG1_RL1/` | 1604A (2016-04) | 38.211, 38.212 |
| RAN2 | L2/L3 (MAC, RLC, PDCP, RRC) | `tsg_ran/WG2_RL2/` | 1605A (2016-05) | 38.300, 38.321 |
| RAN3 | Network architecture | `tsg_ran/WG3_Iu/` | 1606A (2016-06) | 38.401, 38.413 |
| RAN4 | RF and performance requirements | `tsg_ran/WG4_Radio/` | 1612A (2016-12) | 38.101-1, 38.104 |
| RAN5 | Conformance testing | `tsg_ran/WG5_Test_ex-T1/` | 1709A (2017-09) | 38.508, 38.521 |

## Collected data

Check counts by WG in [collection scope and verification](../cleanup-guide.md).

## Guides

- [Meeting documents](meetings.md)
- [Change request collection procedure](change-requests.md)
- [Specification collection by release](../specs/release-aware-collection.md)
- [Shared WG email collection guide](../emails.md)
