# actions/actions.py
from typing import Any, Text, Dict, List
from rasa_sdk import Action, Tracker
from rasa_sdk.executor import CollectingDispatcher
import re
import math
import requests
from datetime import datetime, timedelta

# Currency conversion rates (demo rates - replace with live API in production)
CURRENCY_RATES = {
    ("USD", "INR"): 83.50,
    ("EUR", "INR"): 90.25,
    ("GBP", "INR"): 103.75,
    ("JPY", "INR"): 0.56,
    ("AUD", "INR"): 54.25,
    ("CAD", "INR"): 61.50,
    ("SGD", "INR"): 61.80,
    ("USD", "EUR"): 0.92,
    ("USD", "GBP"): 0.80,
    ("EUR", "USD"): 1.09,
    ("GBP", "USD"): 1.25,
    ("INR", "USD"): 1/83.50,
    ("INR", "EUR"): 1/90.25,
    ("INR", "GBP"): 1/103.75,
}

def parse_currency_query(text: str):
    """Parse currency conversion queries from natural language"""
    # Patterns to match: "convert 100 USD to INR", "50 dollars in rupees", etc.
    patterns = [
        r"(\d+(?:\.\d+)?)\s*([A-Za-z]{3}|dollars?|rupees?|euros?|pounds?)\s*(?:to|in)\s*([A-Za-z]{3}|rupees?|dollars?|euros?|pounds?)",
        r"convert\s+(\d+(?:\.\d+)?)\s*([A-Za-z]{3}|dollars?|rupees?|euros?|pounds?)\s*(?:to|in)\s*([A-Za-z]{3}|rupees?|dollars?|euros?|pounds?)",
        r"(\d+(?:\.\d+)?)\s*([A-Za-z]{3}|dollars?|rupees?|euros?|pounds?)\s*=\s*\?\s*([A-Za-z]{3}|rupees?|dollars?|euros?|pounds?)"
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            amount = float(match.group(1))
            from_cur = match.group(2).upper()
            to_cur = match.group(3).upper()
            
            # Normalize currency names
            currency_map = {
                "DOLLARS": "USD", "DOLLAR": "USD",
                "RUPEES": "INR", "RUPEE": "INR", "RS": "INR",
                "EUROS": "EUR", "EURO": "EUR",
                "POUNDS": "GBP", "POUND": "GBP"
            }
            
            from_cur = currency_map.get(from_cur, from_cur)
            to_cur = currency_map.get(to_cur, to_cur)
            
            return amount, from_cur, to_cur
    
    return None

def parse_income_from_text(text: str):
    """Extract income amount from text"""
    patterns = [
        r"(?:earn|make|income|salary).*?(\d+(?:,\d+)*(?:\.\d+)?)",
        r"(\d+(?:,\d+)*(?:\.\d+)?).*?(?:per month|monthly|salary|income)",
        r"my.*?(?:income|salary).*?(\d+(?:,\d+)*(?:\.\d+)?)",
        r"(\d+(?:,\d+)*(?:\.\d+)?).*?(?:rupees?|rs\.?|₹)"
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            amount_str = match.group(1).replace(',', '')
            return float(amount_str)
    
    return None

class ActionBudgetCalculator(Action):
    """Calculate budget based on 50/30/20 rule and provide detailed breakdown"""
    
    def name(self) -> Text:
        return "action_budget_calculator"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        text = tracker.latest_message.get("text", "")
        
        # Try to get income from entity or parse from text
        income = tracker.get_slot("income")
        if not income:
            income = parse_income_from_text(text)
        
        if not income:
            dispatcher.utter_message(
                text="Please tell me your monthly income as a number (e.g., 'I earn 25000 per month' or 'My salary is 40000')."
            )
            return []

        # 50/30/20 Budget breakdown
        needs = round(income * 0.5, 2)
        wants = round(income * 0.3, 2)
        savings_investments = round(income * 0.2, 2)
        
        # Further breakdown of savings
        emergency_fund = round(savings_investments * 0.4, 2)
        investments = round(savings_investments * 0.5, 2)
        additional_savings = round(savings_investments * 0.1, 2)
        
        # Calculate annual projections
        annual_savings = savings_investments * 12
        projected_10_year = annual_savings * 10 + (annual_savings * 10 * 0.12)  # Assuming 12% returns
        
        message = f"""
💰 **Budget Plan for Monthly Income: ₹{income:,.0f}**

📊 **50/30/20 Breakdown:**
🏠 **Needs (50%)**: ₹{needs:,.0f}
   • Rent, groceries, utilities, transport, EMIs
   
🎯 **Wants (30%)**: ₹{wants:,.0f}
   • Entertainment, dining out, shopping, hobbies
   
💼 **Savings & Investments (20%)**: ₹{savings_investments:,.0f}

💡 **Recommended Savings Split:**
🚨 **Emergency Fund (40%)**: ₹{emergency_fund:,.0f}/month
   • Target: 6 months expenses = ₹{needs * 6:,.0f}
   
📈 **Investments (50%)**: ₹{investments:,.0f}/month
   • SIP in mutual funds, stocks, gold
   
🏦 **Additional Savings (10%)**: ₹{additional_savings:,.0f}/month
   • Fixed deposits, liquid funds

🎯 **Wealth Projection:**
📅 **Annual Savings**: ₹{annual_savings:,.0f}
💰 **10-Year Wealth** (12% returns): ₹{projected_10_year:,.0f}

💡 **Pro Tips:**
• Automate savings on salary day
• Track expenses for first 30 days
• Adjust ratios based on life stage
• Increase investment % with income growth

Want help with SIP planning or investment advice? Just ask!
"""
        
        dispatcher.utter_message(text=message)
        return []

class ActionCurrencyConvert(Action):
    """Convert currencies with live or demo rates"""
    
    def name(self) -> Text:
        return "action_currency_convert"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        text = tracker.latest_message.get("text", "")
        
        # Parse currency conversion request
        parsed = parse_currency_query(text)
        if not parsed:
            dispatcher.utter_message(
                text="I couldn't understand the currency conversion request. Try: 'convert 100 USD to INR' or '50 dollars in rupees'"
            )
            return []
        
        amount, from_cur, to_cur = parsed
        
        # Check for same currency
        if from_cur == to_cur:
            dispatcher.utter_message(text=f"₹{amount:,.2f} {from_cur} is ₹{amount:,.2f} {to_cur}")
            return []
        
        # Get exchange rate
        rate = CURRENCY_RATES.get((from_cur, to_cur))
        
        if rate:
            converted = round(amount * rate, 2)
            
            # Additional context for major currencies
            context = ""
            if from_cur == "USD" and to_cur == "INR":
                context = "\n💡 USD-INR is influenced by global economic factors, RBI policies, and trade balance."
            elif from_cur == "INR" and to_cur == "USD":
                context = "\n💡 Great for international investments or travel planning!"
            
            message = f"""
💱 **Currency Conversion**

{amount:,.2f} {from_cur} = ₹{converted:,.2f} {to_cur}
📊 Exchange Rate: 1 {from_cur} = {rate} {to_cur}
📅 Rate Date: {datetime.now().strftime('%d %b %Y')} (Demo rates)
{context}

💡 **Note**: These are demo rates. For live rates, use banking apps or financial websites.
"""
            
            dispatcher.utter_message(text=message)
        else:
            # Try reverse rate
            reverse_rate = CURRENCY_RATES.get((to_cur, from_cur))
            if reverse_rate:
                converted = round(amount / reverse_rate, 2)
                dispatcher.utter_message(
                    text=f"💱 {amount:,.2f} {from_cur} ≈ {converted:,.2f} {to_cur}\n📊 Rate: 1 {to_cur} = {reverse_rate} {from_cur}"
                )
            else:
                supported_pairs = ", ".join([f"{pair[0]}-{pair[1]}" for pair in list(CURRENCY_RATES.keys())[:10]])
                dispatcher.utter_message(
                    text=f"Sorry, I don't have the rate for {from_cur} → {to_cur}.\n\n🌐 Supported pairs include: {supported_pairs}"
                )
        
        return []

class ActionPortfolioAdvisor(Action):
    """Provide personalized investment portfolio advice"""
    
    def name(self) -> Text:
        return "action_portfolio_advisor"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        # Get user context from conversation
        text = tracker.latest_message.get("text", "").lower()
        age = tracker.get_slot("age") or 25  # Default age
        risk_level = tracker.get_slot("risk_level") or "moderate"
        
        # Determine risk profile from text
        if any(word in text for word in ["conservative", "safe", "low risk", "stable"]):
            risk_profile = "Conservative"
            equity_percent = 30
            debt_percent = 60
            gold_percent = 10
        elif any(word in text for word in ["aggressive", "high risk", "growth"]):
            risk_profile = "Aggressive"
            equity_percent = 80
            debt_percent = 15
            gold_percent = 5
        else:
            risk_profile = "Moderate"
            equity_percent = 60
            debt_percent = 30
            gold_percent = 10

        message = f"""
📊 **Personalized Investment Portfolio - {risk_profile} Profile**

🎯 **Recommended Asset Allocation:**

📈 **Equity ({equity_percent}%)**
   • Large Cap Funds: {equity_percent//2}%
   • Mid Cap Funds: {equity_percent//3}%
   • Small Cap/International: {equity_percent - equity_percent//2 - equity_percent//3}%

🏦 **Debt ({debt_percent}%)**
   • Liquid Funds: {debt_percent//3}%
   • Short-term Debt: {debt_percent//2}%
   • Long-term Debt: {debt_percent - debt_percent//3 - debt_percent//2}%

🥇 **Gold ({gold_percent}%)**
   • Gold ETFs or Digital Gold

💡 **Implementation Strategy:**
1️⃣ Start with index funds (low cost)
2️⃣ Gradually add mid-cap exposure
3️⃣ Review and rebalance annually
4️⃣ Increase equity as you learn more

📱 **Recommended Platforms:**
• Zerodha Coin (Direct funds)
• Groww (Beginner-friendly)
• Kuvera (Portfolio tracking)

🎯 **SIP Recommendation:**
For ₹10,000 monthly SIP:
• Equity: ₹{(10000 * equity_percent)//100:,}
• Debt: ₹{(10000 * debt_percent)//100:,}
• Gold: ₹{(10000 * gold_percent)//100:,}

Want specific fund recommendations or SIP calculations?
"""
        
        dispatcher.utter_message(text=message)
        return []

class ActionRetirementCalculator(Action):
    """Calculate retirement corpus and provide planning advice"""
    
    def name(self) -> Text:
        return "action_retirement_calculator"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        text = tracker.latest_message.get("text", "")
        
        # Parse age and other parameters
        age_match = re.search(r"(\d+).*?years?.*?old", text)
        current_age = int(age_match.group(1)) if age_match else 25
        
        retirement_age = 60
        life_expectancy = 80
        years_to_retirement = retirement_age - current_age
        retirement_years = life_expectancy - retirement_age
        
        # Parse monthly expenses or use default
        expense_match = re.search(r"(?:spend|expense|need).*?(\d+(?:,\d+)*)", text)
        current_monthly_expenses = int(expense_match.group(1).replace(',', '')) if expense_match else 30000
        
        # Calculations
        inflation_rate = 0.06  # 6% inflation
        return_rate = 0.12     # 12% investment returns
        
        # Future monthly expenses at retirement
        future_monthly_expenses = current_monthly_expenses * ((1 + inflation_rate) ** years_to_retirement)
        
        # Total retirement corpus needed
        retirement_corpus = future_monthly_expenses * 12 * retirement_years / (1 + inflation_rate - 0.04)  # 4% withdrawal rate
        
        # Monthly SIP needed
        fv_factor = (((1 + return_rate/12) ** (years_to_retirement * 12)) - 1) / (return_rate/12)
        monthly_sip_needed = retirement_corpus / fv_factor
        
        message = f"""
🏖️ **Retirement Planning Analysis**

👤 **Your Profile:**
• Current Age: {current_age} years
• Retirement Age: {retirement_age} years
• Years to Retirement: {years_to_retirement} years
• Current Monthly Expenses: ₹{current_monthly_expenses:,}

💰 **Retirement Calculations:**

📈 **Future Monthly Expenses** (at retirement): ₹{future_monthly_expenses:,.0f}
   • Inflation impact over {years_to_retirement} years @ 6%

🎯 **Retirement Corpus Needed**: ₹{retirement_corpus:,.0f}
   • To maintain lifestyle for {retirement_years} years

💼 **Monthly SIP Required**: ₹{monthly_sip_needed:,.0f}
   • Assuming 12% annual returns
   • Starting immediately

📊 **Wealth Building Breakdown:**
• Total Invested: ₹{monthly_sip_needed * 12 * years_to_retirement:,.0f}
• Returns Generated: ₹{retirement_corpus - (monthly_sip_needed * 12 * years_to_retirement):,.0f}
• Corpus Multiple: {retirement_corpus / (monthly_sip_needed * 12 * years_to_retirement):.1f}x

💡 **Pro Tips:**
1️⃣ Start early - every year delay increases SIP by 15-20%
2️⃣ Review and increase SIP annually
3️⃣ Mix of equity + debt + EPF/PPF
4️⃣ Consider tax-saving investments

🎯 **Action Plan:**
• Start SIP of ₹{monthly_sip_needed/2:,.0f} immediately
• Increase by 10% annually
• Diversify across asset classes
• Review portfolio every 2 years

Ready to start your retirement SIP planning?
"""
        
        dispatcher.utter_message(text=message)
        return []

class ActionEmergencyFundCalculator(Action):
    """Calculate emergency fund requirements"""
    
    def name(self) -> Text:
        return "action_emergency_fund_calculator"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        text = tracker.latest_message.get("text", "")
        
        # Parse monthly expenses
        income = parse_income_from_text(text)
        expense_match = re.search(r"(?:spend|expense|cost).*?(\d+(?:,\d+)*)", text)
        
        if expense_match:
            monthly_expenses = float(expense_match.group(1).replace(',', ''))
        elif income:
            monthly_expenses = income * 0.7  # Assume 70% of income as expenses
        else:
            monthly_expenses = 25000  # Default assumption

        # Calculate emergency fund targets
        basic_fund = monthly_expenses * 3      # 3 months
        recommended_fund = monthly_expenses * 6  # 6 months
        ideal_fund = monthly_expenses * 12     # 12 months (for entrepreneurs/unstable income)
        
        # Monthly saving targets for different timelines
        monthly_save_1_year = recommended_fund / 12
        monthly_save_2_year = recommended_fund / 24
        
        message = f"""
🚨 **Emergency Fund Calculator**

💰 **Based on Monthly Expenses: ₹{monthly_expenses:,.0f}**

🎯 **Emergency Fund Targets:**

🟢 **Minimum (3 months)**: ₹{basic_fund:,.0f}
   • For stable job + dual income households

🟡 **Recommended (6 months)**: ₹{recommended_fund:,.0f}
   • Standard recommendation for most people

🔴 **Ideal (12 months)**: ₹{ideal_fund:,.0f}
   • For entrepreneurs, single income, job uncertainty

📈 **Savings Strategy:**

⚡ **Quick Build (1 year)**: ₹{monthly_save_1_year:,.0f}/month
🐢 **Steady Build (2 years)**: ₹{monthly_save_2_year:,.0f}/month

🏦 **Where to Keep Emergency Fund:**
1️⃣ **Savings Account**: 60% (instant access)
2️⃣ **Liquid Funds**: 30% (1-day access, better returns)
3️⃣ **Fixed Deposits**: 10% (higher returns, 1-week access)

💡 **Emergency Fund Rules:**
✅ Separate from investment accounts
✅ Easily accessible without penalties
✅ Don't chase high returns - safety first
✅ Replenish immediately after use

🎯 **Priority Order:**
1. Build basic emergency fund (₹{basic_fund:,.0f})
2. Pay off high-interest debt
3. Increase to recommended fund (₹{recommended_fund:,.0f})
4. Start investing for wealth building

💡 **Pro Tip:** Automate transfer of ₹{monthly_save_2_year:,.0f} monthly to separate "Emergency" account!

Need help setting up systematic savings plan?
"""
        
        dispatcher.utter_message(text=message)
        return []

class ActionSavingsGoalPlanner(Action):
    """Plan savings for specific financial goals"""
    
    def name(self) -> Text:
        return "action_savings_goal_planner"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        text = tracker.latest_message.get("text", "").lower()
        
        # Identify goal type and amount
        goal_types = {
            "car": {"amount": 800000, "timeline": 4, "name": "Car Purchase"},
            "house": {"amount": 2000000, "timeline": 8, "name": "House Down Payment"},
            "vacation": {"amount": 200000, "timeline": 1, "name": "Dream Vacation"},
            "wedding": {"amount": 1500000, "timeline": 3, "name": "Wedding"},
            "education": {"amount": 1000000, "timeline": 5, "name": "Higher Education"}
        }
        
        # Detect goal from text
        detected_goal = None
        for goal, details in goal_types.items():
            if goal in text:
                detected_goal = details
                break
        
        # Parse custom amount and timeline if provided
        amount_match = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:lakhs?|thousands?|crores?)?", text)
        timeline_match = re.search(r"(\d+)\s*(?:years?|months?)", text)
        
        if amount_match:
            amount = float(amount_match.group(1).replace(',', ''))
            # Convert to proper units
            if "lakh" in text:
                amount *= 100000
            elif "crore" in text:
                amount *= 10000000
            elif "thousand" in text:
                amount *= 1000
        else:
            amount = detected_goal["amount"] if detected_goal else 500000
            
        if timeline_match:
            timeline = float(timeline_match.group(1))
            if "month" in text:
                timeline = timeline / 12  # Convert to years
        else:
            timeline = detected_goal["timeline"] if detected_goal else 3
            
        goal_name = detected_goal["name"] if detected_goal else "Financial Goal"
        
        # Calculations
        months = int(timeline * 12)
        monthly_savings_simple = amount / months
        
        # With investment returns (assuming 8% for short-term goals)
        return_rate = 0.08 if timeline > 2 else 0.06
        monthly_rate = return_rate / 12
        
        if timeline > 0.5:  # For goals > 6 months, consider investment
            fv_factor = (((1 + monthly_rate) ** months) - 1) / monthly_rate
            monthly_sip = amount / fv_factor
        else:
            monthly_sip = monthly_savings_simple
        
        # Investment strategy based on timeline
        if timeline <= 1:
            strategy = "💰 Liquid Funds + Savings Account (Safety first)"
            expected_return = "4-6%"
        elif timeline <= 3:
            strategy = "🏦 Debt Funds + Some Equity (Conservative)"
            expected_return = "6-8%"
        else:
            strategy = "📈 Balanced Portfolio (Debt 60% + Equity 40%)"
            expected_return = "8-10%"

        message = f"""
🎯 **{goal_name} Planning**

💰 **Goal Details:**
• Target Amount: ₹{amount:,.0f}
• Timeline: {timeline:.1f} years ({months} months)

💡 **Savings Required:**

💼 **Simple Savings**: ₹{monthly_savings_simple:,.0f}/month
   • No investment returns

📈 **Smart Investing**: ₹{monthly_sip:,.0f}/month
   • With {expected_return} returns
   • **You save**: ₹{monthly_savings_simple - monthly_sip:,.0f}/month!

🎯 **Recommended Strategy:**
{strategy}

📊 **Goal Breakdown:**
• Total Invested: ₹{monthly_sip * months:,.0f}
• Returns Generated: ₹{amount - (monthly_sip * months):,.0f}
• Goal Achievement: {timeline:.1f} years

💡 **Action Plan:**
1️⃣ Open dedicated goal-based investment
2️⃣ Set up monthly SIP of ₹{monthly_sip:,.0f}
3️⃣ Review progress quarterly
4️⃣ Adjust if income increases

🏦 **Investment Options:**
• **Short-term (<2 years)**: Liquid funds, debt funds
• **Medium-term (2-5 years)**: Balanced advantage funds
• **Long-term (>5 years)**: Equity mutual funds

📱 **Platforms**: Groww, Zerodha Coin, Kuvera, ET Money

Ready to start your goal-based SIP? Need help choosing specific funds?
"""
        
        dispatcher.utter_message(text=message)
        return []

class ActionEMICalculator(Action):
    """Calculate EMI for loans"""
    
    def name(self) -> Text:
        return "action_emi_calculator"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        text = tracker.latest_message.get("text", "")
        
        # Parse loan amount
        amount_match = re.search(r"(?:loan|borrow).*?(\d+(?:,\d+)*(?:\.\d+)?)", text)
        if not amount_match:
            amount_match = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)", text)
        
        # Parse years
        years_match = re.search(r"(\d+)\s*(?:years?|yr)", text)
        
        # Parse interest rate
        rate_match = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
        
        if not amount_match:
            dispatcher.utter_message(
                text="Please specify the loan amount (e.g., 'EMI for 500000 loan for 10 years')"
            )
            return []
            
        loan_amount = float(amount_match.group(1).replace(',', ''))
        years = int(years_match.group(1)) if years_match else 10
        
        # Determine loan type and default rates
        if any(word in text.lower() for word in ["home", "housing", "house"]):
            loan_type = "Home Loan"
            interest_rate = rate_match.group(1) if rate_match else 8.5
        elif any(word in text.lower() for word in ["car", "auto", "vehicle"]):
            loan_type = "Car Loan"
            interest_rate = rate_match.group(1) if rate_match else 9.5
        elif any(word in text.lower() for word in ["personal"]):
            loan_type = "Personal Loan"
            interest_rate = rate_match.group(1) if rate_match else 15.0
        elif any(word in text.lower() for word in ["education", "study"]):
            loan_type = "Education Loan"
            interest_rate = rate_match.group(1) if rate_match else 10.5
        else:
            loan_type = "General Loan"
            interest_rate = rate_match.group(1) if rate_match else 12.0
            
        interest_rate = float(interest_rate)
        months = years * 12
        monthly_rate = interest_rate / (12 * 100)
        
        # EMI Calculation
        if monthly_rate > 0:
            emi = loan_amount * monthly_rate * ((1 + monthly_rate) ** months) / (((1 + monthly_rate) ** months) - 1)
        else:
            emi = loan_amount / months
            
        total_payment = emi * months
        total_interest = total_payment - loan_amount
        
        # EMI affordability check (should be < 40% of income)
        recommended_income = (emi / 0.4)
        
        message = f"""
💳 **{loan_type} EMI Calculator**

💰 **Loan Details:**
• Principal Amount: ₹{loan_amount:,.0f}
• Interest Rate: {interest_rate}% per annum
• Loan Tenure: {years} years ({months} months)

📊 **EMI Breakdown:**

💼 **Monthly EMI**: ₹{emi:,.0f}
💰 **Total Payment**: ₹{total_payment:,.0f}
💸 **Total Interest**: ₹{total_interest:,.0f}
📈 **Interest %**: {(total_interest/loan_amount)*100:.1f}% of principal

💡 **Affordability Analysis:**
• **Recommended Income**: ₹{recommended_income:,.0f}/month
• **EMI to Income Ratio**: Should be <40%

🎯 **Loan Optimization Tips:**

⚡ **Prepayment Impact:**
• Extra ₹5,000/month saves: ₹{total_interest * 0.25:,.0f} interest
• Reduces tenure by: ~{years * 0.3:.1f} years

📈 **Interest Rate Shopping:**
• 1% lower rate saves: ₹{(emi - (loan_amount * (monthly_rate - 0.01/12) * ((1 + (monthly_rate - 0.01/12)) ** months) / (((1 + (monthly_rate - 0.01/12)) ** months) - 1))) * months:,.0f} over loan term

🏦 **Rate Comparison ({loan_type}):**
• SBI: 8.5-9.0% (Home), 9.5-11% (Car)
• HDFC: 8.5-9.5% (Home), 9.0-11.5% (Car)  
• ICICI: 8.5-9.5% (Home), 9.5-12% (Car)

💡 **Pro Tips:**
✅ Compare rates from 3+ banks
✅ Check for processing fees
✅ Consider loan against securities (lower rates)
✅ Maintain good credit score (750+)

Need help comparing different loan options or planning prepayments?
"""
        
        dispatcher.utter_message(text=message)
        return []

class ActionTaxCalculator(Action):
    """Calculate income tax and suggest tax-saving investments"""
    
    def name(self) -> Text:
        return "action_tax_calculator"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        text = tracker.latest_message.get("text", "")
        
        # Parse annual income
        income = parse_income_from_text(text)
        if income:
            annual_income = income * 12
        else:
            annual_match = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:per year|annually|lpa)", text)
            if annual_match:
                annual_income = float(annual_match.group(1).replace(',', ''))
                if "lpa" in text.lower():
                    annual_income *= 100000
            else:
                annual_income = 600000  # Default 6 LPA
        
        # Tax calculation for FY 2023-24 (Old regime)
        def calculate_tax_old_regime(income):
            if income <= 250000:
                return 0
            elif income <= 500000:
                return (income - 250000) * 0.05
            elif income <= 1000000:
                return 12500 + (income - 500000) * 0.20
            else:
                return 112500 + (income - 1000000) * 0.30
        
        # New tax regime (FY 2023-24)
        def calculate_tax_new_regime(income):
            if income <= 300000:
                return 0
            elif income <= 600000:
                return (income - 300000) * 0.05
            elif income <= 900000:
                return 15000 + (income - 600000) * 0.10
            elif income <= 1200000:
                return 45000 + (income - 900000) * 0.15
            elif income <= 1500000:
                return 90000 + (income - 1200000) * 0.20
            else:
                return 150000 + (income - 1500000) * 0.30
        
        tax_old = calculate_tax_old_regime(annual_income)
        tax_new = calculate_tax_new_regime(annual_income)
        
        # Tax saving potential under old regime
        max_80c_deduction = min(150000, annual_income * 0.25)  # Realistic 80C investment
        other_deductions = 50000  # 80D, NPS, etc.
        
        taxable_income_with_savings = annual_income - max_80c_deduction - other_deductions
        tax_after_savings = calculate_tax_old_regime(max(0, taxable_income_with_savings))
        tax_saved = tax_old - tax_after_savings
        
        # Add cess
        tax_old_final = tax_old * 1.04  # 4% cess
        tax_new_final = tax_new * 1.04
        tax_after_savings_final = tax_after_savings * 1.04
        
        message = f"""
📊 **Income Tax Calculator (FY 2023-24)**

💰 **Income Details:**
• Annual Income: ₹{annual_income:,.0f}
• Monthly Income: ₹{annual_income/12:,.0f}

💸 **Tax Liability:**

🔴 **Old Tax Regime**: ₹{tax_old_final:,.0f}
🟢 **New Tax Regime**: ₹{tax_new_final:,.0f}
✅ **Better Option**: {"New Regime" if tax_new_final < tax_old_final else "Old Regime"}
💰 **You Save**: ₹{abs(tax_old_final - tax_new_final):,.0f}

🎯 **Tax Optimization (Old Regime):**

💼 **80C Investments (₹1.5L limit):**
• ELSS Mutual Funds: ₹{max_80c_deduction * 0.5:,.0f}
• PPF: ₹{max_80c_deduction * 0.3:,.0f}
• ULIP/Life Insurance: ₹{max_80c_deduction * 0.2:,.0f}

🏥 **Other Deductions:**
• 80D (Health Insurance): ₹25,000-50,000
• NPS Additional (80CCD): ₹50,000
• Home Loan Interest: Up to ₹2,00,000

💰 **Tax After Optimization**: ₹{tax_after_savings_final:,.0f}
🎉 **Total Tax Saved**: ₹{tax_saved * 1.04:,.0f}

📈 **Investment Recommendations:**

🎯 **ELSS Funds** (Tax + Growth):
• Axis Long Term Equity Fund
• Mirae Asset Tax Saver Fund
• DSP Tax Saver Fund

🏦 **Safe Options**:
• PPF (15-year lock-in, 7.1% returns)
• NSC (5-year, 6.8% returns)
• Tax Saver FDs

💡 **Pro Tax Tips:**
1️⃣ Spread investments across financial year
2️⃣ ELSS has only 3-year lock-in vs PPF's 15 years
3️⃣ Keep investment receipts safe
4️⃣ File returns by July 31st

📱 **Tax-saving Investment Platforms:**
• Zerodha Coin (ELSS funds)
• Groww (Comprehensive)
• ClearTax (Tax filing + investment)

Want specific ELSS fund recommendations or tax-saving strategy?
"""
        
        dispatcher.utter_message(text=message)
        return []

class ActionInsuranceCalculator(Action):
    """Calculate insurance needs and provide recommendations"""
    
    def name(self) -> Text:
        return "action_insurance_calculator"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        text = tracker.latest_message.get("text", "").lower()
        
        # Parse income and age
        income = parse_income_from_text(text)
        annual_income = (income * 12) if income else 600000
        
        age_match = re.search(r"(\d+).*?years?.*?old", text)
        age = int(age_match.group(1)) if age_match else 30
        
        # Determine insurance type focus
        if any(word in text for word in ["life", "term"]):
            focus = "life"
        elif any(word in text for word in ["health", "medical"]):
            focus = "health"
        else:
            focus = "comprehensive"
        
        # Life Insurance Calculation (10-15x annual income)
        life_cover_conservative = annual_income * 10
        life_cover_recommended = annual_income * 15
        
        # Term insurance premium (approximate)
        if age <= 25:
            premium_per_lakh = 400
        elif age <= 35:
            premium_per_lakh = 600
        elif age <= 45:
            premium_per_lakh = 1200
        else:
            premium_per_lakh = 2500
            
        annual_term_premium = (life_cover_recommended / 100000) * premium_per_lakh
        
        # Health Insurance
        if age <= 30:
            health_cover = 500000
            health_premium = 8000
        elif age <= 40:
            health_cover = 1000000
            health_premium = 15000
        else:
            health_cover = 1500000
            health_premium = 25000

        message = f"""
🛡️ **Insurance Needs Analysis**

👤 **Your Profile:**
• Age: {age} years
• Annual Income: ₹{annual_income:,.0f}

💼 **Life Insurance Recommendation:**

🎯 **Term Life Cover Needed:**
• Conservative: ₹{life_cover_conservative:,.0f} (10x income)
• **Recommended**: ₹{life_cover_recommended:,.0f} (15x income)

💰 **Term Insurance Cost:**
• Annual Premium: ₹{annual_term_premium:,.0f}
• Monthly Cost: ₹{annual_term_premium/12:,.0f}
• Cost as % of Income: {(annual_term_premium/annual_income)*100:.2f}%

🏥 **Health Insurance:**

💊 **Health Cover Needed**: ₹{health_cover:,.0f}
• Annual Premium: ₹{health_premium:,.0f}
• Family Floater Option: +50% premium

🔍 **Why These Amounts?**

**Life Insurance Logic:**
• Cover existing loans/EMIs
• Family's living expenses (10-15 years)
• Children's education costs
• Spouse's financial independence

**Health Insurance Logic:**
• Average hospitalization: ₹1-3 lakhs
• Critical illness treatment: ₹5-15 lakhs
• Medical inflation: 10-15% annually

💡 **Insurance Strategy by Age:**

**20s-30s**: High term cover + basic health
**30s-40s**: Increase health cover + top-up plans  
**40s+**: Critical illness + senior citizen plans

🏆 **Top Insurance Companies:**

**Term Insurance:**
• HDFC Life Click 2 Protect Plus
• ICICI Pru iProtect Smart
• SBI eShield

**Health Insurance:**
• Star Health Comprehensive
• Care Rising Star
• HDFC ERGO My Health Suraksha

💰 **Total Annual Cost:**
• Term Life: ₹{annual_term_premium:,.0f}
• Health: ₹{health_premium:,.0f}
• **Total**: ₹{annual_term_premium + health_premium:,.0f}
• **% of Income**: {((annual_term_premium + health_premium)/annual_income)*100:.1f}%

🎯 **Action Steps:**
1️⃣ Buy term insurance online (lowest premiums)
2️⃣ Get health insurance before age 35
3️⃣ Don't mix insurance with investment
4️⃣ Review coverage every 3-5 years

📱 **Buy Online**: PolicyBazaar, Turtlemint, direct company websites

Need help comparing specific insurance plans?
"""
        
        dispatcher.utter_message(text=message)
        return []

# Initialize action file
class ActionDefaultFallback(Action):
    """Fallback action for unrecognized queries"""
    
    def name(self) -> Text:
        return "action_default_fallback"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        message = """
I didn't quite understand that. Here's what I can help you with:

💰 **Budgeting**: "Create budget for 25000 salary"
📈 **Investing**: "Investment advice for beginners"  
💱 **Currency**: "Convert 100 USD to INR"
🏦 **Loans**: "Calculate EMI for 500000 loan"
💼 **Insurance**: "Life insurance calculation"
📊 **Tax**: "Tax planning for 8 lakh income"
🎯 **Goals**: "Save for car in 3 years"

Just ask me anything about personal finance!
"""
        dispatcher.utter_message(text=message)
        return []