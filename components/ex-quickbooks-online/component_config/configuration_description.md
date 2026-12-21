1. Application Authorization   
        - By authorizing the application, KBC will safely communicate with QuickBooks API to handle the final authorization for API requests.  
           
2. Company ID   
        - To obtain Company ID:  
            QuickBooks Login -> Settings(Top right corner) -> "Account and Setting" -> "Billing & Subscription"  
    **Note: Please do not input and skip the spaces in between the Company ID**   

3. Data Request   
    - User has to specify the application's endpoint
    - **Note: Please ensure signed-in user has the required privileges to access the endpoints**

    #### Constraints
    - Quickbooks Extractor is unable to parse the listed reports below generically. The JSON returns of the requested reports will be output as *ONE* cell. The priamry key for these tables are start_date and end_date which enable users to run the component incrementally.
    - Records cannot parse
        1. CashFlow
        2. GeneralLedger
        3. ProfitAndLossDetail
        4. TransactionList
        5. TrialBalance
    
4. Date Parameters
    - If start_date and end_date are not specified, component will request the API with the endpoint's default parameter, Fiscal Year to Date
    - Accepted formats: YYYY-MM-DD, PrevMonthStart, PrevMonthEnd or a relative date such as "40 days ago" or "today"
    - Include Class in GeneralLedger (`include_class`, default off): adds the Class column to a dated GeneralLedger report. QuickBooks places it after Location, so the report columns after it move one position
    - Include home currency amounts in GeneralLedger (`include_home_currency`, default off): for a multicurrency company adds the home currency amounts, which are empty otherwise. QuickBooks may place the new columns between the existing ones, so later columns can move

5. Destination
    - Data endpoint tables (e.g. Invoice, Customer) are always overwritten; the Load Type setting currently has no effect.
    - Report tables are kept per report and period (primary key ReportName, StartPeriod, EndPeriod): a run for a new period adds a row, a run for the same period updates it.
    - Replace report tables (`destination.replace_report_tables`, default off): every run overwrites the report tables with the latest result. A report that returns no data leaves its table unchanged.

### Docker Version: 0.2.0 ###
