#include "mod.h"
#include "prop.h"


// the nemesis particles don't show up on the client side for some reason
// from investigating, C_TFPlayer::ShouldShowNemesisIcon returns false
// and the specific part that fails in there is the call to CTFPlayerShared::IsPlayerDominated


namespace Mod::MvM::Dominations
{
	constexpr uint8_t s_Buf[] = {
#ifdef PLATFORM_64BITS
		0x80, 0xbb, 0x1e, 0x0d, 0x00, 0x00, 0x00,  // +0x0000 cmp     byte ptr [rbx+0D1Eh], 0
		0x49, 0x89, 0xc0,                          // +0x0007 mov     r8, rax
		0x75, 0xd3,                                // +0x000a jnz     short loc_ACEB86
#else
		0x89, 0xc2,                               // +0000  mov edx,eax
		0x8b, 0x45, 0xd0,                         // +0002  mov eax,[ebp-0x30]
		0x80, 0xb8, 0x72, 0x0c, 0x00, 0x00, 0x00, // +0005  cmp byte ptr [eax+m_bPlayingMannVsMachine],0x0
		0x75, 0xd1,                               // +000C  jnz -0x2f
#endif
	};
	
	struct CPatch_CTFGameRules_CalcDominationAndRevenge : public CPatch
	{
		CPatch_CTFGameRules_CalcDominationAndRevenge() : CPatch(sizeof(s_Buf)) {}
		
		virtual const char *GetFuncName() const override { return "CTFGameRules::CalcDominationAndRevenge [clone]"; }
		virtual uint32_t GetFuncOffMin() const override  { return 0x0000; }
		virtual uint32_t GetFuncOffMax() const override  { return 0x0100; } // @ 0x007e
		
		virtual bool GetVerifyInfo(ByteBuf& buf, ByteBuf& mask) const override
		{
			buf.CopyFrom(s_Buf);
			
			int off_CTFGameRules_m_bPlayingMannVsMachine;
			if (!Prop::FindOffset(off_CTFGameRules_m_bPlayingMannVsMachine, "CTFGameRules", "m_bPlayingMannVsMachine")) return false;
			
#ifdef PLATFORM_64BITS
			buf.SetDword(0x00 + 2, (uint32_t)off_CTFGameRules_m_bPlayingMannVsMachine);
			
			mask[0x0a + 1] = 0x00;
#else
			buf.SetDword(0x05 + 2, (uint32_t)off_CTFGameRules_m_bPlayingMannVsMachine);
			
			mask[0x02 + 2] = 0x00;
			mask[0x0c + 1] = 0x00;
#endif
			
			return true;
		}
		
		virtual bool GetPatchInfo(ByteBuf& buf, ByteBuf& mask) const override
		{
			/* NOP out the conditional jump for MvM mode */
#ifdef PLATFORM_64BITS
			buf .SetRange(0x0a, 2, 0x90);
			mask.SetRange(0x0a, 2, 0xff);
#else
			buf .SetRange(0x0c, 2, 0x90);
			mask.SetRange(0x0c, 2, 0xff);
#endif
			
			return true;
		}
	};
	
	
	class CMod : public IMod
	{
	public:
		CMod() : IMod("MvM:Dominations")
		{
			this->AddPatch(new CPatch_CTFGameRules_CalcDominationAndRevenge());
		}
	};
	CMod s_Mod;
	
	
	ConVar cvar_enable("sig_mvm_dominations", "0", FCVAR_NOTIFY | FCVAR_GAMEDLL,
		"Mod: enable domination and revenge in MvM mode",
		[](IConVar *pConVar, const char *pOldValue, float flOldValue){
			s_Mod.Toggle(static_cast<ConVar *>(pConVar)->GetBool());
		});
}

