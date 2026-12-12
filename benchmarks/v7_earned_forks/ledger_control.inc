// Laboratory-only restore of accounting recorded after an archived decision.
if(line.rfind("LABACCOUNT ",0)==0){
    std::istringstream message(line.substr(11));
    double credit, debit;
    if(!bot || ledger.mode!="directed" || !(message>>credit>>debit) ||
       !std::isfinite(credit) || !std::isfinite(debit) || credit<0. || debit<0.)
        throw std::runtime_error("invalid historical search account");
    ledger.credited=credit;
    ledger.charged=debit;
    ledger.balance=credit-debit;
    std::cout<<"{\"credit\":"<<number(ledger.credited)<<",\"debit\":"<<number(ledger.charged)<<"}"<<std::endl;
    continue;
}
if(line=="LABGETACCOUNT"){
    std::cout<<"{\"credit\":"<<number(ledger.credited)<<",\"debit\":"<<number(ledger.charged)<<"}"<<std::endl;
    continue;
}
