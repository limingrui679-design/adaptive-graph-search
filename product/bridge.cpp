// Ranking and instrumentation adapter. See retrieval-LICENSE.txt for engine.hpp.
#include <cstdint>
static bool tracing;
static int trace_count;
static double events[256][8];
static void observe(int block, double lo, double hi, double bound, double threshold,
                    bool skip, double added, double candidates) {
    if (!tracing || trace_count >= 256) return;
    double* row=events[trace_count++];
    row[0]=block; row[1]=lo; row[2]=hi; row[3]=bound; row[4]=threshold;
    row[5]=skip; row[6]=added; row[7]=candidates;
}
#include "kernel.hpp"
using namespace retrieval;
#define API(name) extern "C" __attribute__((export_name(#name)))
static constexpr unsigned max_docs=5183, max_terms=64, max_k=100;
static unsigned input[max_docs + max_terms*(1+max_docs*2)];
static double output[8+max_k*2];
static Index index_;
static Query query;
static std::vector<Term> terms;
static unsigned docs;
API(buffer) unsigned* buffer() {return input;}
API(trace) double* trace() {return &events[0][0];}
API(initialize) int initialize(unsigned n) {
    if (!n || n>max_docs) return 0;
    index_.set_docs(input,n);
    docs=n;
    return 1;
}
API(prepare) int prepare(unsigned count) {
    if (!docs || count>max_terms) return 0;
    query.clear();
    terms.resize(count);
    unsigned *p=input;
    for (auto &term:terms) {
        unsigned n=*p++;
        if (!n || n>docs) return 0;
        term.block_upper.assign((docs+63)/64,0);
        term.postings.resize(n);
        term.upper=0;
        for(auto &posting:term.postings) {
            unsigned doc=*p++, impact=*p++;
            if (doc>=docs || !impact) return 0;
            posting={doc,impact};
            auto &b=term.block_upper[doc/64];
            b=std::max(b,posting.impact);
            term.upper=std::max(term.upper,b);
        }
        query.push_back(&term);
    }
    return 1;
}
API(run) double* run(int method,unsigned k,int capture) {
    if (!docs || !k || k>max_k) return nullptr;
    tracing=capture;
    trace_count=0;
    Result result;
    switch(method) {
    case 0: result=index_.dense(query,k); break;
    case 1: result=index_.exhaustive(query,k); break;
    case 2: result=index_.wand(query,k); break;
    case 3: result=index_.block_max(query,k); break;
    case 4: result=index_.best_first(query,k); break;
    default: return nullptr;
    }
    const auto &w=result.work;
    output[0]=w.posting_scores_added; output[1]=w.candidates_scored;
    output[2]=w.bound_checks; output[3]=w.seek_calls;
    output[4]=w.blocks_checked; output[5]=w.blocks_skipped;
    output[6]=trace_count; output[7]=result.hits.size();
    auto p=output+8;
    for(auto [id,score]:result.hits) {*p++=id; *p++=score;}
    return output;
}
