# Feature dictionary

Every feature uses only the payment itself and strictly earlier payments. Fraud labels and the customer ID are never
features. *Late-train AUC* tests one feature alone: learned on days 1-40, measured on days 62-102 (0.5 = guessing).
Features at 0.505 or below were dropped. *Importance* is the share of the model's total gain.

Vesta calculated the C, D, V, M and id fields. We assume they were known at payment time, but cannot check this.

## Amount

3 of 3 kept, 2.4% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| amount_log | Log of the amount in USD | 0.645 | 1.6% |
| amount_cents | Cents part of the amount | 0.696 | 0.7% |
| amount_over_2_decimals | 1 if the amount has more than two decimals (may be converted currency) | 0.621 | 0.1% |

## Time

2 of 2 kept, 1.1% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| relative_hour | Hour within the relative day (not clock time) | 0.552 | 0.7% |
| relative_weekday | Position within a 7-day cycle (not a known weekday) | 0.507 | 0.4% |

## Customer history

10 of 10 kept, 4.0% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| cust_amount_mean_30d | Average earlier amount of this estimated customer, last 30 days | 0.578 | 1.0% |
| cust_seconds_since_last | Seconds since the previous payment by this estimated customer | 0.659 | 0.7% |
| cust_amount_std_30d | Spread of earlier amounts of this estimated customer, last 30 days | 0.555 | 0.7% |
| cust_amount_vs_mean | This amount divided by the estimated customer's earlier average | 0.548 | 0.6% |
| cust_amount_z | How unusual this amount is for this estimated customer | 0.546 | 0.3% |
| cust_count_7d | Earlier payments by this estimated customer in the last 7d | 0.624 | 0.3% |
| cust_count_30d | Earlier payments by this estimated customer in the last 30d | 0.570 | 0.2% |
| cust_same_amount_30d | Earlier payments of exactly this amount by the customer, 30 days | 0.555 | 0.1% |
| cust_count_24h | Earlier payments by this estimated customer in the last 24h | 0.613 | 0.1% |
| cust_count_1h | Earlier payments by this estimated customer in the last 1h | 0.576 | 0.0% |

## Card history

9 of 9 kept, 10.7% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| card_amount_mean_30d | Average earlier amount of this card number (card1), last 30 days | 0.640 | 1.8% |
| card_amount_std_30d | Spread of earlier amounts of this card number (card1), last 30 days | 0.601 | 1.6% |
| card_count_30d | Earlier payments by this card number (card1) in the last 30d | 0.521 | 1.6% |
| card_amount_vs_mean | This amount divided by the card number (card1)'s earlier average | 0.542 | 1.4% |
| card_amount_z | How unusual this amount is for this card number (card1) | 0.551 | 1.3% |
| card_count_7d | Earlier payments by this card number (card1) in the last 7d | 0.549 | 1.2% |
| card_seconds_since_last | Seconds since the previous payment by this card number (card1) | 0.572 | 0.9% |
| card_count_24h | Earlier payments by this card number (card1) in the last 24h | 0.555 | 0.7% |
| card_count_1h | Earlier payments by this card number (card1) in the last 1h | 0.555 | 0.2% |

## First seen

3 of 6 kept, 0.1% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| first_seen_customer_device | 1 if first time in the data: customer + device | 0.640 | 0.1% |
| first_seen_customer_email | 1 if first time in the data: customer + email | 0.526 | 0.0% |
| first_seen_customer | 1 if first time in the data: customer | 0.510 | 0.0% |
| first_seen_card | 1 if first time in the data: card | 0.498 | dropped |
| first_seen_card_address | 1 if first time in the data: card + address | 0.497 | dropped |
| first_seen_card_email | 1 if first time in the data: card + email | 0.503 | dropped |

## Product and card

10 of 10 kept, 7.2% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| card2 | Vesta card, address or distance field | 0.643 | 2.2% |
| addr1 | Vesta card, address or distance field | 0.638 | 1.7% |
| card5 | Vesta card, address or distance field | 0.624 | 0.9% |
| dist1 | Vesta card, address or distance field | 0.609 | 0.7% |
| card6 | Card type | 0.648 | 0.6% |
| ProductCD | Product code (meaning not disclosed) | 0.647 | 0.4% |
| dist2 | Vesta card, address or distance field | 0.574 | 0.3% |
| card3 | Vesta card, address or distance field | 0.619 | 0.3% |
| card4 | Card network | 0.508 | 0.1% |
| addr2 | Vesta card, address or distance field | 0.630 | 0.0% |

## Email

3 of 3 kept, 1.9% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| R_emaildomain | Recipient email domain | 0.642 | 0.9% |
| P_emaildomain | Purchaser email domain | 0.551 | 0.7% |
| same_email_domain | 1 if purchaser and recipient email domains match | 0.657 | 0.3% |

## Match flags

9 of 9 kept, 1.9% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| M5 | Vesta match flag, 1 = match | 0.514 | 0.6% |
| M4 | Vesta match flag (M0, M1, M2) | 0.636 | 0.5% |
| M6 | Vesta match flag, 1 = match | 0.688 | 0.3% |
| M3 | Vesta match flag, 1 = match | 0.642 | 0.2% |
| M8 | Vesta match flag, 1 = match | 0.609 | 0.1% |
| M9 | Vesta match flag, 1 = match | 0.612 | 0.1% |
| M2 | Vesta match flag, 1 = match | 0.617 | 0.1% |
| M7 | Vesta match flag, 1 = match | 0.605 | 0.1% |
| M1 | Vesta match flag, 1 = match | 0.632 | 0.0% |

## C counts

13 of 14 kept, 21.2% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| C13 | Vesta count, exact meaning masked | 0.614 | 3.6% |
| C4 | Vesta count, exact meaning masked | 0.697 | 3.5% |
| C1 | Vesta count, exact meaning masked | 0.603 | 2.4% |
| C14 | Vesta count, exact meaning masked | 0.624 | 2.3% |
| C8 | Vesta count, exact meaning masked | 0.702 | 1.5% |
| C12 | Vesta count, exact meaning masked | 0.655 | 1.4% |
| C2 | Vesta count, exact meaning masked | 0.617 | 1.4% |
| C10 | Vesta count, exact meaning masked | 0.697 | 1.3% |
| C11 | Vesta count, exact meaning masked | 0.587 | 1.1% |
| C6 | Vesta count, exact meaning masked | 0.589 | 0.9% |
| C7 | Vesta count, exact meaning masked | 0.632 | 0.8% |
| C5 | Vesta count, exact meaning masked | 0.663 | 0.5% |
| C9 | Vesta count, exact meaning masked | 0.686 | 0.5% |
| C3 | Vesta count, exact meaning masked | 0.501 | dropped |

## D gaps

19 of 20 kept, 13.7% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| D2 | Vesta gap in days, exact meaning masked | 0.632 | 2.0% |
| D15 | Vesta gap in days, exact meaning masked | 0.590 | 1.5% |
| D1_minus_D10 | Account age minus D10, in days | 0.530 | 1.3% |
| D1_minus_D15 | Account age minus D15, in days | 0.510 | 1.1% |
| D4 | Vesta gap in days, exact meaning masked | 0.558 | 1.1% |
| D3 | Vesta gap in days, exact meaning masked | 0.639 | 1.0% |
| D1 | Vesta gap in days, behaves like account age | 0.612 | 0.9% |
| D10 | Vesta gap in days, exact meaning masked | 0.603 | 0.9% |
| D8 | Vesta gap in days, exact meaning masked | 0.632 | 0.9% |
| D5 | Vesta gap in days, exact meaning masked | 0.669 | 0.5% |
| D1_minus_D2 | Account age minus D2, in days | 0.587 | 0.4% |
| D1_minus_D11 | Account age minus D11, in days | 0.635 | 0.4% |
| D11 | Vesta gap in days, exact meaning masked | 0.648 | 0.3% |
| D12 | Vesta gap in days, exact meaning masked | 0.621 | 0.3% |
| D6 | Vesta gap in days, exact meaning masked | 0.620 | 0.2% |
| D14 | Vesta gap in days, exact meaning masked | 0.624 | 0.2% |
| D9 | Vesta gap in days, exact meaning masked | 0.644 | 0.2% |
| D13 | Vesta gap in days, exact meaning masked | 0.610 | 0.2% |
| D7 | Vesta gap in days, exact meaning masked | 0.599 | 0.2% |
| D1_minus_D4 | Account age minus D4, in days | 0.503 | dropped |

## Identity

34 of 39 kept, 4.7% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| id_20 | Vesta identity field, numeric | 0.631 | 0.6% |
| id_02 | Vesta identity field, numeric | 0.679 | 0.6% |
| id_01 | Vesta identity field, numeric | 0.696 | 0.5% |
| id_19 | Vesta identity field, numeric | 0.625 | 0.4% |
| id_17 | Vesta identity field, numeric | 0.685 | 0.3% |
| id_13 | Vesta identity field, numeric | 0.671 | 0.3% |
| id_05 | Vesta identity field, numeric | 0.688 | 0.3% |
| id_06 | Vesta identity field, numeric | 0.686 | 0.3% |
| browser_family | Browser, without version (versions drift) | 0.683 | 0.2% |
| id_38 | Vesta identity field, category | 0.686 | 0.2% |
| id_12 | Vesta identity field, category | 0.686 | 0.1% |
| id_18 | Vesta identity field, numeric | 0.577 | 0.1% |
| DeviceType | Mobile or desktop | 0.692 | 0.1% |
| id_09 | Vesta identity field, numeric | 0.642 | 0.1% |
| id_32 | Vesta identity field, numeric | 0.507 | 0.1% |
| os_family | Operating system, without version (versions drift) | 0.523 | 0.1% |
| id_03 | Vesta identity field, numeric | 0.632 | 0.1% |
| id_35 | Vesta identity field, category | 0.690 | 0.0% |
| id_15 | Vesta identity field, category | 0.692 | 0.0% |
| id_36 | Vesta identity field, category | 0.682 | 0.0% |
| id_37 | Vesta identity field, category | 0.688 | 0.0% |
| id_04 | Vesta identity field, numeric | 0.631 | 0.0% |
| id_11 | Vesta identity field, numeric | 0.687 | 0.0% |
| id_21 | Vesta identity field, numeric | 0.510 | 0.0% |
| id_16 | Vesta identity field, category | 0.681 | 0.0% |
| id_25 | Vesta identity field, numeric | 0.512 | 0.0% |
| id_28 | Vesta identity field, category | 0.694 | 0.0% |
| id_10 | Vesta identity field, numeric | 0.643 | 0.0% |
| id_24 | Vesta identity field, numeric | 0.511 | 0.0% |
| id_29 | Vesta identity field, category | 0.694 | 0.0% |
| id_22 | Vesta identity field, numeric | 0.513 | 0.0% |
| has_identity | 1 if device and network data exists | 0.686 | 0.0% |
| id_23 | Vesta identity field, category | 0.507 | 0.0% |
| id_27 | Vesta identity field, category | 0.513 | 0.0% |
| id_07 | Vesta identity field, numeric | 0.503 | dropped |
| id_08 | Vesta identity field, numeric | 0.503 | dropped |
| id_14 | Vesta identity field, numeric | 0.447 | dropped |
| id_26 | Vesta identity field, numeric | 0.500 | dropped |
| id_34 | Vesta identity field, category | 0.489 | dropped |

## Frequency

6 of 6 kept, 6.9% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| freq_card1 | Share of train payments with this card1 | 0.610 | 2.5% |
| freq_addr1 | Share of train payments with this addr1 | 0.627 | 1.8% |
| freq_P_emaildomain | Share of train payments with this P_emaildomain | 0.551 | 1.1% |
| freq_DeviceInfo | Share of train payments with this DeviceInfo | 0.640 | 0.7% |
| freq_R_emaildomain | Share of train payments with this R_emaildomain | 0.645 | 0.5% |
| freq_id_33 | Share of train payments with this id_33 | 0.527 | 0.4% |

## Missing values

6 of 7 kept, 0.7% of importance.

| Feature | Meaning | Late-train AUC | Importance |
|---|---|---:|---:|
| missing_D | Number of missing D columns | 0.654 | 0.3% |
| missing_V | Number of missing V columns | 0.687 | 0.3% |
| missing_M | Number of missing M columns | 0.606 | 0.1% |
| missing_addr1 | 1 if addr1 is missing | 0.629 | 0.0% |
| missing_R_emaildomain | 1 if R_emaildomain is missing | 0.673 | 0.0% |
| missing_dist1 | 1 if dist1 is missing | 0.602 | 0.0% |
| missing_P_emaildomain | 1 if P_emaildomain is missing | 0.501 | dropped |

## V columns

103 of 139 kept, 23.4% of importance.

Vesta's own engineered features, meaning masked. One was kept from each cluster of similar columns.

Used: V1, V2, V5, V7, V8, V10, V13, V17, V23, V30, V34, V36, V37, V40, V44, V48, V52, V54, V56, V59, V67, V70, V76, V80, V86, V91, V94, V95, V96, V98, V100, V103, V104, V105, V109, V114, V115, V123, V124, V126, V127, V129, V130, V134, V136, V139, V167, V169, V170, V173, V175, V180, V181, V184, V188, V197, V202, V203, V205, V209, V210, V211, V214, V219, V220, V221, V223, V228, V234, V237, V238, V240, V244, V250, V252, V260, V262, V263, V264, V266, V271, V273, V275, V279, V281, V282, V283, V284, V289, V290, V296, V297, V298, V299, V300, V303, V306, V307, V309, V310, V313, V314, V320
