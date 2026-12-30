using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Numerics;
using System.Runtime.CompilerServices;
using System.Threading;
using System.Threading.Tasks;

namespace NumerisBestEight {
  public sealed class BestSet {
    public int Target { get; set; }
    public int MatchCount { get; set; }
    public int[] Numbers { get; set; }
    public long TiedOptima { get; set; }
  }
  public sealed class SearchResult {
    public string Algorithm { get; set; }
    public int NumberCount { get; set; }
    public int TrialCount { get; set; }
    public long CheckedCandidates { get; set; }
    public long ExpectedCandidates { get; set; }
    public bool Complete { get; set; }
    public long ElapsedMilliseconds { get; set; }
    public BestSet[] Sets { get; set; }
  }
  internal struct Prefix {
    public int D, Index;
    public ulong Mask;
  }
  internal sealed class State {
    public int[] Counts = new int[3];
    public ulong[] Masks = new ulong[3];
    public long[] Ties = new long[3];
    public State(int[] seed) {
      for (int i=0; i<3; i++) { Counts[i]=seed[i]; Masks[i]=255UL; }
    }
  }
  public static class Searcher {
    public static long Choose(int n, int k) {
      if (n<k) return 0;
      long result=1;
      for (int i=1; i<=k; i++) result=result*(n-k+i)/i;
      return result;
    }
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static bool LexSmaller(ulong a, ulong b) {
      ulong diff=a^b;
      if (diff==0) return false;
      return (a & (diff & unchecked(0UL-diff)))!=0;
    }
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static ulong Score(ulong a0, ulong a1, ulong a2, ulong b0, ulong b1, ulong b2) {
      ulong s0=a0^b0, c0=a0&b0, t1=a1^b1;
      ulong s1=t1^c0, c1=(a1&b1)|(t1&c0), s2=a2^b2^c1;
      ulong h3=s0&s1&~s2, h4=~s0&~s1&s2, h5=s0&~s1&s2, h6=~s0&s1&s2;
      return (ulong)BitOperations.PopCount(h3) + ((ulong)BitOperations.PopCount(h4)<<16) + ((ulong)BitOperations.PopCount(h5)<<32) + ((ulong)BitOperations.PopCount(h6)<<48);
    }
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static void Update(State state, int target, int count, ulong mask) {
      if (count<state.Counts[target]) return;
      if (count>state.Counts[target]) {
        state.Counts[target]=count; state.Masks[target]=mask; state.Ties[target]=1;
      } else {
        state.Ties[target]++;
        if (LexSmaller(mask,state.Masks[target])) state.Masks[target]=mask;
      }
    }
    public static SearchResult Solve(int n, int[][] draws, int threads, string progressPath) {
      if (n<8 || n>49 || draws.Length==0 || draws.Length>=65536) throw new ArgumentException("Invalid search dimensions.");
      int drawSize=draws[0].Length;
      if (drawSize!=5 && drawSize!=6) throw new ArgumentException("Draws must contain five or six main balls.");
      int firstTarget=drawSize-2, scoreShift=(firstTarget-3)*16;
      var watch=Stopwatch.StartNew();
      int blocks=(draws.Length+63)/64, stride=blocks*3;
      ulong[] bits=new ulong[n];
      for (int i=0; i<n; i++) bits[i]=1UL<<i;
      ulong[] membership=new ulong[n*blocks];
      int[] seed=new int[3];
      for (int i=0; i<draws.Length; i++) {
        if (draws[i].Length!=drawSize) throw new ArgumentException("Inconsistent main-ball count.");
        ulong drawMask=0;
        foreach (int number in draws[i]) {
          if (number<0 || number>=n || (drawMask&bits[number])!=0) throw new ArgumentException("Invalid ball.");
          drawMask|=bits[number]; membership[number*blocks+i/64]|=1UL<<(i%64);
        }
        int count=BitOperations.PopCount(drawMask&255UL);
        if (count>=firstTarget && count<=drawSize) seed[count-firstTarget]++;
      }
      int[] c2=new int[n], c3=new int[n], c4=new int[n];
      for (int i=0; i<n; i++) { c2[i]=(int)Choose(i,2); c3[i]=(int)Choose(i,3); c4[i]=(int)Choose(i,4); }
      ulong[] planes=new ulong[(int)Choose(n,4)*stride];
      var prefixes=new List<Prefix>((int)Choose(n-4,4));
      for (int a=0; a<n-3; a++) for (int b=a+1; b<n-2; b++)
      for (int c=b+1; c<n-1; c++) for (int d=c+1; d<n; d++) {
        int index=a+c2[b]+c3[c]+c4[d], start=index*stride;
        for (int block=0; block<blocks; block++) {
          ulong p0=0,p1=0,p2=0;
          int[] selected={a,b,c,d};
          foreach (int ball in selected) {
            ulong x=membership[ball*blocks+block], carry0=p0&x;
            p0^=x; ulong carry1=p1&carry0; p1^=carry0; p2^=carry1;
          }
          planes[start+block]=p0; planes[start+blocks+block]=p1; planes[start+2*blocks+block]=p2;
        }
        if (d<=n-5) prefixes.Add(new Prefix { D=d, Index=start, Mask=bits[a]|bits[b]|bits[c]|bits[d] });
      }
      long processed=0, expected=Choose(n,8);
      var global=new State(seed); var gate=new object();
      Timer progress=null;
      if (!String.IsNullOrEmpty(progressPath)) progress=new Timer(_ => {
        try { File.WriteAllText(progressPath,"{\"checked\":"+Interlocked.Read(ref processed)+",\"total\":"+expected+",\"elapsed_ms\":"+watch.ElapsedMilliseconds+"}"); } catch (IOException) { }
      },null,2000,5000);
      Parallel.For<State>(0,prefixes.Count,new ParallelOptions { MaxDegreeOfParallelism=Math.Max(1,threads) },
        ()=>new State(seed), (index,loop,state)=> {
          Prefix prefix=prefixes[index]; int pa=prefix.Index; long checkedHere=0;
          for (int e=prefix.D+1; e<n-3; e++) for (int f=e+1; f<n-2; f++)
          for (int g=f+1; g<n-1; g++) {
            int suffixBase=e+c2[f]+c3[g]; ulong maskBase=prefix.Mask|bits[e]|bits[f]|bits[g];
            for (int h=g+1; h<n; h++) {
              int pb=(suffixBase+c4[h])*stride; ulong packed=0;
              for (int block=0; block<blocks; block++) packed+=Score(
                planes[pa+block],planes[pa+blocks+block],planes[pa+2*blocks+block],
                planes[pb+block],planes[pb+blocks+block],planes[pb+2*blocks+block]);
              packed>>=scoreShift;
              ulong mask=maskBase|bits[h];
              Update(state,0,(int)(packed&65535UL),mask);
              Update(state,1,(int)((packed>>16)&65535UL),mask);
              Update(state,2,(int)((packed>>32)&65535UL),mask);
              checkedHere++;
            }
          }
          Interlocked.Add(ref processed,checkedHere); return state;
        }, state=> {
          lock(gate) for (int i=0; i<3; i++) {
            if (state.Counts[i]>global.Counts[i]) {
              global.Counts[i]=state.Counts[i]; global.Masks[i]=state.Masks[i]; global.Ties[i]=state.Ties[i];
            } else if (state.Counts[i]==global.Counts[i]) {
              global.Ties[i]+=state.Ties[i];
              if (LexSmaller(state.Masks[i],global.Masks[i])) global.Masks[i]=state.Masks[i];
            }
          }
        });
      if (progress!=null) progress.Dispose();
      var sets=new BestSet[3];
      for (int i=0; i<3; i++) {
        var selected=new List<int>(8);
        for (int ball=0; ball<n; ball++) if ((global.Masks[i]&bits[ball])!=0) selected.Add(ball+1);
        sets[i]=new BestSet { Target=i+firstTarget, MatchCount=global.Counts[i], Numbers=selected.ToArray(), TiedOptima=global.Ties[i] };
      }
      watch.Stop();
      return new SearchResult { Algorithm="exhaustive-bitslice-v1", NumberCount=n, TrialCount=draws.Length,
        CheckedCandidates=processed, ExpectedCandidates=expected, Complete=processed==expected,
        ElapsedMilliseconds=watch.ElapsedMilliseconds, Sets=sets };
    }
  }
}
