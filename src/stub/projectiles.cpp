#include "stub/projectiles.h"
#include "mem/extract.h"

#ifdef SE_IS_TF2
#if defined _LINUX

static constexpr uint8_t s_Buf_CTFProjectile_Arrow_ArrowTouch[] = {
#ifdef PLATFORM_64BITS // F3 0F 10 40 ? F3 0F 5C 87 ? ? ? ? 0F 2F 05 ? ? ? ? 0F 83
	0xf3, 0x0f, 0x10, 0x40, 0x0c,						// +0x0000 movss   xmm0, dword ptr [rax+0Ch]
	0xf3, 0x0f, 0x5c, 0x87, 0xf0, 0x06, 0x00, 0x00,		// +0x0005 subss   xmm0, dword ptr [rdi+6F0h]
	0x0f, 0x2f, 0x05, 0x28, 0xb4, 0x4c, 0x00,			// +0x000d comiss  xmm0, cs:flt_15AEB14
	0x0f, 0x83, 0x7e, 0x06, 0x00, 0x00,					// +0x0014 jnb     loc_10E3D70
#else
	// GCC 14 ELF32: read curtime; subtract initialization time; compare age threshold.
	0x8b, 0x00,										// +0x0000 mov     eax, [eax]
	0xf3, 0x0f, 0x10, 0x40, 0x0c,					// +0x0002 movss   xmm0, dword ptr [eax+0Ch]
	0xf3, 0x0f, 0x5c, 0x81, 0x00, 0x00, 0x00, 0x00,	// +0x0007 subss   xmm0, dword ptr [ecx+568h]
	0x0f, 0x2f, 0x83, 0x00, 0x00, 0x00, 0x00,		// +0x000f comiss  xmm0, ds:(dword_11B4674 - 17A5000h)[ebx]
	0x0f, 0x83, 0x00, 0x00, 0x00, 0x00,				// +0x0016 jnb     loc_D1B0C8
#endif
};

struct CExtract_CTFProjectile_Arrow_ArrowTouch : public IExtract<uint32_t>
{
	using T = uint32_t;
	
	CExtract_CTFProjectile_Arrow_ArrowTouch() : IExtract<T>(sizeof(s_Buf_CTFProjectile_Arrow_ArrowTouch)) {}
	
	virtual bool GetExtractInfo(ByteBuf& buf, ByteBuf& mask) const override
	{
#ifdef PLATFORM_64BITS
		buf.CopyFrom(s_Buf_CTFProjectile_Arrow_ArrowTouch);
		
		mask.SetRange(0x00 + 4, 1, 0x00);
		mask.SetRange(0x05 + 4, 4, 0x00);
		mask.SetRange(0x0d + 3, 4, 0x00);
		mask.SetRange(0x14 + 2, 4, 0x00);

		return true;
#else
		buf.CopyFrom(s_Buf_CTFProjectile_Arrow_ArrowTouch);
		mask.SetRange(0x0b, 4, 0x00);
		mask.SetRange(0x12, 4, 0x00);
		mask.SetRange(0x18, 4, 0x00);
		return true;
#endif
	}
	
	virtual const char *GetFuncName() const override   { return "CTFProjectile_Arrow::ArrowTouch"; }
	virtual uint32_t GetFuncOffMin() const override    {
		return 0x0000;
	}
	virtual uint32_t GetFuncOffMax() const override    {
		return 0x40;
	}
	virtual uint32_t GetExtractOffset() const override {
#ifdef PLATFORM_64BITS
		return 0x0005 + 4;
#else
		return 0x0b;
#endif
	}

};

#elif defined _WINDOWS

using CExtract_CTFProjectile_Arrow_ArrowTouch = IExtractStub;

#endif

#endif


IMPL_SENDPROP(CHandle<CBaseEntity>, CBaseProjectile, m_hOriginalLauncher, CBaseProjectile);

MemberVFuncThunk<const CBaseProjectile *, int> CBaseProjectile::vt_GetProjectileType(TypeName<CBaseProjectile>(), "CBaseProjectile::GetProjectileType");
#ifdef SE_IS_TF2
MemberVFuncThunk<const CBaseProjectile *, bool, bool> CBaseProjectile::vt_IsDestroyable(TypeName<CBaseProjectile>(), "CBaseProjectile::IsDestroyable");
#else
MemberVFuncThunk<const CBaseProjectile *, bool> CBaseProjectile::vt_IsDestroyable(TypeName<CBaseProjectile>(), "CBaseProjectile::IsDestroyable");
#endif
MemberVFuncThunk<const CBaseProjectile *, void, bool, bool> CBaseProjectile::vt_Destroy(TypeName<CBaseProjectile>(), "CBaseProjectile::Destroy");
MemberVFuncThunk<CBaseProjectile *, void, CBaseEntity*> CBaseProjectile::vt_SetLauncher(TypeName<CBaseProjectile>(), "CBaseProjectile::SetLauncher");
MemberVFuncThunk<CBaseProjectile *, bool> CBaseProjectile::vt_CanCollideWithTeammates(TypeName<CBaseProjectile>(), "CBaseProjectile::CanCollideWithTeammates");

	
IMPL_SENDPROP(float, CBaseGrenade, m_DmgRadius, CBaseGrenade);

MemberFuncThunk<const CBaseGrenade *, CBaseEntity *> CBaseGrenade::ft_GetThrower("CBaseGrenade::GetThrower");
MemberFuncThunk<CBaseGrenade *, void, CBaseEntity *> CBaseGrenade::ft_SetThrower("CBaseGrenade::SetThrower");

MemberVFuncThunk<const CBaseGrenade *, float> CBaseGrenade::vt_GetDamageRadius(TypeName<CBaseGrenade>(), "CBaseGrenade::GetDamageRadius");

#ifdef SE_IS_TF2
MemberVFuncThunk<CTFBaseProjectile *, void, float> CTFBaseProjectile::vt_SetDamage(TypeName<CTFBaseProjectile>(), "CTFBaseProjectile::SetDamage");
MemberVFuncThunk<CTFBaseProjectile *, float> CTFBaseProjectile::vt_GetDamage(TypeName<CTFBaseProjectile>(), "CTFBaseProjectile::GetDamage");

MemberFuncThunk<CTFBaseProjectile *, void, CBaseEntity *> CTFBaseProjectile::ft_SetScorer("CTFBaseProjectile::SetScorer");

IMPL_SENDPROP(Vector,               CTFBaseRocket, m_vInitialVelocity, CTFBaseRocket);
IMPL_SENDPROP(int,                  CTFBaseRocket, m_iDeflected,       CTFBaseRocket);
IMPL_SENDPROP(CHandle<CBaseEntity>, CTFBaseRocket, m_hLauncher,        CTFBaseRocket);

MemberVFuncThunk<CTFBaseRocket *, void, trace_t *, CBaseEntity *> CTFBaseRocket::vt_Explode    (TypeName<CTFBaseRocket>(), "CTFBaseRocket::Explode");
MemberVFuncThunk<const CTFBaseRocket *, int>                      CTFBaseRocket::vt_GetWeaponID(TypeName<CTFBaseRocket>(), "CTFBaseRocket::GetWeaponID");
MemberVFuncThunk<const CTFBaseRocket *, float>                    CTFBaseRocket::vt_GetRadius  (TypeName<CTFBaseRocket>(), "CTFBaseRocket::GetRadius");

MemberFuncThunk<const CTFBaseRocket *, CBasePlayer *> CTFBaseRocket::ft_GetOwnerPlayer("CTFBaseRocket::GetOwnerPlayer");

MemberFuncThunk<CTFProjectile_EnergyBall *, void, CBaseEntity *> CTFProjectile_EnergyBall::ft_SetScorer("CTFProjectile_EnergyBall::SetScorer");


MemberFuncThunk<CTFProjectile_Flare *, void, CBaseEntity *> CTFProjectile_Flare::ft_SetScorer("CTFProjectile_Flare::SetScorer");

IMPL_SENDPROP(bool, CTFProjectile_Flare, m_bCritical, CTFProjectile_Flare);


MemberFuncThunk<CTFProjectile_EnergyRing *, float> CTFProjectile_EnergyRing::ft_GetInitialVelocity("CTFProjectile_EnergyRing::GetInitialVelocity");

MemberFuncThunk<CTFProjectile_Rocket *, void, CBaseEntity *> CTFProjectile_Rocket::ft_SetScorer("CTFProjectile_Rocket::SetScorer");

IMPL_SENDPROP(bool, CTFProjectile_Rocket, m_bCritical, CTFProjectile_Rocket);


IMPL_EXTRACT(float, CTFProjectile_Arrow, m_flTimeInit, new CExtract_CTFProjectile_Arrow_ArrowTouch());
IMPL_SENDPROP(bool, CTFProjectile_Arrow, m_bCritical, CTFProjectile_Arrow);
IMPL_REL_BEFORE(CUtlVector<int>, CTFProjectile_Arrow, m_HitEntities, m_flTimeInit, 0);
IMPL_REL_BEFORE(EHANDLE, CTFProjectile_Arrow, m_pTrail, m_bCritical, 0, bool, bool);
IMPL_REL_AFTER(bool, CTFProjectile_Arrow, m_bPenetrate, m_bCritical);
IMPL_SENDPROP(bool, CTFProjectile_Arrow, m_bArrowAlight, CTFProjectile_Arrow);
IMPL_SENDPROP(int, CTFProjectile_Arrow, m_iProjectileType, CTFProjectile_Arrow);
IMPL_REL_AFTER(int, CTFProjectile_Arrow, m_iWeaponId, m_iProjectileType);

MemberFuncThunk<CTFProjectile_Arrow *, void, CBaseEntity *> CTFProjectile_Arrow::ft_SetScorer("CTFProjectile_Arrow::SetScorer");

//MemberFuncThunk<const CTFProjectile_Arrow *, bool> CTFProjectile_Arrow::ft_CanPenetrate("CTFBaseRocket::GetOwnerPlayer");
//MemberFuncThunk<CTFProjectile_Arrow *, void, bool> CTFProjectile_Arrow::ft_SetPenetrate("CTFBaseRocket::GetOwnerPlayer");

StaticFuncThunk<CTFProjectile_Arrow *,const Vector &, const QAngle &, const float, const float, int, CBaseEntity *, CBaseEntity *> CTFProjectile_Arrow::ft_Create("CTFProjectile_Arrow::Create");


IMPL_SENDPROP(Vector, CTFProjectile_BallOfFire, m_vecInitialVelocity, CTFProjectile_BallOfFire);
IMPL_REL_AFTER(bool, CTFProjectile_BallOfFire, m_bLandedBonusDamage, m_vecInitialVelocity, bool, bool, bool);


IMPL_SENDPROP(int,    CTFWeaponBaseGrenadeProj, m_iDeflected,       CTFWeaponBaseGrenadeProj);
IMPL_SENDPROP(bool,   CTFWeaponBaseGrenadeProj, m_bCritical,        CTFWeaponBaseGrenadeProj);
IMPL_SENDPROP(Vector, CTFWeaponBaseGrenadeProj, m_vInitialVelocity, CTFWeaponBaseGrenadeProj);

MemberFuncThunk<CTFWeaponBaseGrenadeProj *, void, const Vector &, const Vector &, CBaseCombatCharacter *, const CTFWeaponInfo &> CTFWeaponBaseGrenadeProj::ft_InitGrenade("CTFWeaponBaseGrenadeProj::InitGrenade");

MemberVFuncThunk<const CTFWeaponBaseGrenadeProj *, int> CTFWeaponBaseGrenadeProj::vt_GetWeaponID(TypeName<CTFWeaponBaseGrenadeProj>(), "CTFWeaponBaseGrenadeProj::GetWeaponID");

MemberFuncThunk<const CTFWeaponBaseGrenadeProj *, void, float> CTFWeaponBaseGrenadeProj::ft_SetDetonateTimerLength("CTFWeaponBaseGrenadeProj::SetDetonateTimerLength");
MemberFuncThunk<CTFWeaponBaseGrenadeProj *, void, trace_t *, int> CTFWeaponBaseGrenadeProj::ft_Explode("CTFWeaponBaseGrenadeProj::Explode");


MemberVFuncThunk<CTFGrenadePipebombProjectile *, void, int> CTFGrenadePipebombProjectile::vt_SetPipebombMode(TypeName<CTFGrenadePipebombProjectile>(), "CTFGrenadePipebombProjectile::SetPipebombMode");

IMPL_SENDPROP(CHandle<CBaseEntity>, CTFGrenadePipebombProjectile, m_hLauncher, CTFGrenadePipebombProjectile);
IMPL_SENDPROP(bool, CTFGrenadePipebombProjectile, m_bTouched, CTFGrenadePipebombProjectile);
IMPL_SENDPROP(int, CTFGrenadePipebombProjectile, m_iType, CTFGrenadePipebombProjectile);
IMPL_SENDPROP(bool, CTFGrenadePipebombProjectile, m_bDefensiveBomb, CTFGrenadePipebombProjectile);
IMPL_REL_BEFORE(float, CTFGrenadePipebombProjectile, m_flFullDamage, m_bDefensiveBomb, 0);

MemberVFuncThunk<CTFProjectile_Throwable *, Vector, const Vector &, const Vector &, const Vector &, float> CTFProjectile_Throwable::vt_GetVelocityVector(TypeName<CTFProjectile_Throwable>(), "CTFProjectile_Throwable::GetVelocityVector");
MemberVFuncThunk<CTFProjectile_Throwable *, const AngularImpulse> CTFProjectile_Throwable::vt_GetAngularImpulse(TypeName<CTFProjectile_Throwable>(), "CTFProjectile_Throwable::GetAngularImpulse");

StaticFuncThunk<CTFStunBall *,const Vector &, const QAngle &, CBaseEntity *> CTFStunBall::ft_Create("CTFStunBall::Create");
StaticFuncThunk<CTFBall_Ornament *,const Vector &, const QAngle &, CBaseEntity *> CTFBall_Ornament::ft_Create("CTFBall_Ornament::Create");
StaticFuncThunk<CTFProjectile_Jar *,const Vector &, const QAngle &, const Vector &, const AngularImpulse &, CBaseCombatCharacter *, const CTFWeaponInfo &> CTFProjectile_Jar::ft_Create("CTFProjectile_Jar::Create");
StaticFuncThunk<CTFProjectile_JarMilk *,const Vector &, const QAngle &, const Vector &, const AngularImpulse &, CBaseCombatCharacter *, const CTFWeaponInfo &> CTFProjectile_JarMilk::ft_Create("CTFProjectile_JarMilk::Create");
StaticFuncThunk<CTFProjectile_Cleaver *,const Vector &, const QAngle &, const Vector &, const AngularImpulse &, CBaseCombatCharacter *, const CTFWeaponInfo &, int> CTFProjectile_Cleaver::ft_Create("CTFProjectile_Cleaver::Create");
StaticFuncThunk<CTFProjectile_JarGas *,const Vector &, const QAngle &, const Vector &, const AngularImpulse &, CBaseCombatCharacter *, const CTFWeaponInfo &> CTFProjectile_JarGas::ft_Create("CTFProjectile_JarGas::Create");
#endif

GlobalThunk<CUtlVector<IBaseProjectileAutoList *>> IBaseProjectileAutoList::m_IBaseProjectileAutoListAutoList("IBaseProjectileAutoList::m_IBaseProjectileAutoListAutoList");
