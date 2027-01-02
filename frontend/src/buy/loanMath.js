export function calculateLoan({ cost, downPayment, downMode, yearlyRate, years, income }) {
  const amount = Number(cost);
  const down = Number(downPayment);
  const rate = Number(yearlyRate);
  const term = Number(years);
  const monthlyIncome = income === "" || income == null ? null : Number(income);
  if (!(Number.isFinite(amount) && amount > 0)) return { error: "Calculate total acquisition cost first." };
  if (downPayment === "" || !Number.isFinite(down) || down < 0 || (downMode === "percent" && down > 100))
    return { error: "Enter a down payment from 0 to the total cost." };
  if (yearlyRate === "" || !Number.isFinite(rate) || rate < 0)
    return { error: "Enter a yearly interest rate of 0% or more." };
  if (years === "" || !Number.isInteger(term) || term < 1 || term > 50)
    return { error: "Enter loan years from 1 to 50." };
  if (monthlyIncome != null && (!Number.isFinite(monthlyIncome) || monthlyIncome <= 0))
    return { error: "Enter a monthly income above 0, or leave it blank." };
  const paidUpfront = downMode === "percent" ? amount * down / 100 : down;
  if (paidUpfront > amount) return { error: "Down payment cannot exceed total acquisition cost." };
  const principal = amount - paidUpfront;
  const months = term * 12;
  const monthlyRate = rate / 1200;
  const emi = principal === 0 ? 0 : monthlyRate === 0 ? principal / months
    : principal * monthlyRate / (1 - Math.pow(1 + monthlyRate, -months));
  const totalPaid = emi * months;
  const totalInterest = Math.max(0, totalPaid - principal);
  const yearly = [];
  let balance = principal;
  for (let year = 1; year <= term; year += 1) {
    let yearPrincipal = 0;
    let yearInterest = 0;
    for (let month = 0; month < 12; month += 1) {
      const interest = balance * monthlyRate;
      const repaid = Math.min(balance, Math.max(0, emi - interest));
      balance = Math.max(0, balance - repaid);
      yearPrincipal += repaid;
      yearInterest += interest;
    }
    yearly.push({ year, principal: yearPrincipal, interest: yearInterest, balance: year === term ? 0 : balance });
  }
  return { principal, paidUpfront, emi, totalInterest, totalPaid, yearly,
    incomeShare: monthlyIncome == null ? null : emi / monthlyIncome * 100 };
}
